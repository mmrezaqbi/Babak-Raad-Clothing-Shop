"""
A small read-only client of the Search Console API, authenticated with a Google service account.
Only the standard library and `cryptography` (already a dependency) are needed. HTTPS_PROXY is honoured.
"""
import base64
import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from django.conf import settings

SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
TOKEN_URI = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/webmasters/v3"
INSPECT = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"
ROW_LIMIT = 25000
TIMEOUT = 30


class SearchConsoleError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def is_configured():
    return bool(settings.GSC_SITE_URL and settings.GSC_CREDENTIALS_FILE)


def _open(request):
    try:
        with urlopen(request, timeout=TIMEOUT) as response:
            return json.loads(response.read() or b"{}")
    except HTTPError as exc:
        body = exc.read().decode(errors="replace")
        try:
            error = json.loads(body)["error"]
            detail = error.get("message", body) if isinstance(error, dict) else json.loads(body).get("error_description", error)
        except (ValueError, KeyError, TypeError):
            detail = body
        raise SearchConsoleError(f"HTTP {exc.code}: {str(detail)[:300]}", exc.code) from exc
    except (URLError, OSError, ValueError) as exc:           # no network, timeout, not JSON
        raise SearchConsoleError(f"Google is unreachable: {getattr(exc, 'reason', exc)}") from exc


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=")


class Client:
    def __init__(self):
        if not is_configured():
            raise SearchConsoleError("GSC_SITE_URL and GSC_CREDENTIALS_FILE are not set.")
        self.site = settings.GSC_SITE_URL
        try:
            with open(settings.GSC_CREDENTIALS_FILE, encoding="utf-8") as handle:
                account = json.load(handle)
            self.email = account["client_email"]
            self.key = serialization.load_pem_private_key(account["private_key"].encode(), password=None)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            # never put the file's content in the message: it holds the private key
            raise SearchConsoleError(f"The service account file cannot be used ({type(exc).__name__}).") from None
        self._token, self._expires = "", 0

    def token(self):
        if self._token and time.time() < self._expires - 60:
            return self._token
        now = int(time.time())
        claims = {"iss": self.email, "scope": SCOPE, "aud": TOKEN_URI, "iat": now, "exp": now + 3600}
        signing_input = b".".join(_b64(json.dumps(part).encode()) for part in ({"alg": "RS256", "typ": "JWT"}, claims))
        signature = self.key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
        form = urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                          "assertion": (signing_input + b"." + _b64(signature)).decode()})
        answer = _open(Request(TOKEN_URI, data=form.encode(),
                               headers={"Content-Type": "application/x-www-form-urlencoded"}))
        self._token, self._expires = answer["access_token"], now + int(answer.get("expires_in", 3600))
        return self._token

    def _call(self, url, body=None):
        headers = {"Authorization": f"Bearer {self.token()}"}
        data = None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        return _open(Request(url, data=data, headers=headers))

    def _property(self):
        return f"{API}/sites/{quote(self.site, safe='')}"

    def search_analytics(self, start, end, dimensions):
        """Every row of the period, page by page."""
        offset = 0
        while True:
            rows = self._call(f"{self._property()}/searchAnalytics/query", {
                "startDate": start.isoformat(), "endDate": end.isoformat(), "dimensions": list(dimensions),
                "rowLimit": ROW_LIMIT, "startRow": offset,
            }).get("rows", [])
            yield from rows
            if len(rows) < ROW_LIMIT:
                return
            offset += ROW_LIMIT

    def sitemaps(self):
        return self._call(f"{self._property()}/sitemaps").get("sitemap", [])

    def inspect(self, url):
        answer = self._call(INSPECT, {"inspectionUrl": url, "siteUrl": self.site})
        return answer.get("inspectionResult", {}).get("indexStatusResult", {})
