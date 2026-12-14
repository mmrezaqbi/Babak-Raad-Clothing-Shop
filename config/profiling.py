"""Query profiling for production: with SLOW_REQUEST_MS set, slow requests are logged with their slowest SQL."""
import logging
import time

from django.conf import settings
from django.core.exceptions import MiddlewareNotUsed
from django.db import connection

log = logging.getLogger("performance")


class SlowRequestMiddleware:
    def __init__(self, get_response):
        if not settings.SLOW_REQUEST_MS:
            raise MiddlewareNotUsed
        self.get_response = get_response

    def __call__(self, request):
        queries = []

        def record(execute, sql, params, many, context):
            started = time.perf_counter()
            try:
                return execute(sql, params, many, context)
            finally:
                queries.append((time.perf_counter() - started, sql))     # SQL only: no parameter values in the log

        started = time.perf_counter()
        with connection.execute_wrapper(record):
            response = self.get_response(request)
        total = (time.perf_counter() - started) * 1000
        if total >= settings.SLOW_REQUEST_MS:
            slowest = "".join(f"\n  {t * 1000:.1f} ms  {sql[:500]}" for t, sql in sorted(queries, reverse=True)[:5])
            log.warning("slow request %s %s: %.0f ms, %d queries (%.0f ms in SQL)%s", request.method,
                        request.path, total, len(queries), sum(t for t, _ in queries) * 1000, slowest)
        return response
