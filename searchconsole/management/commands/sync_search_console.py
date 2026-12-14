from django.core.management.base import BaseCommand, CommandError

from searchconsole.client import Client, SearchConsoleError
from searchconsole.sync import run


class Command(BaseCommand):
    help = "Downloads Google Search Console data for the panel's SEO report. Run it once a day (cron)."

    def add_arguments(self, parser):
        parser.add_argument("--check", action="store_true", help="only test the key, the network and the access")
        parser.add_argument("--days", type=int, help="how many days of figures to download again")
        parser.add_argument("--inspect", type=int, default=200,
                            help="addresses to check in URL Inspection (0 = none, Google allows 2000 a day)")

    def handle(self, *args, check, days, inspect, **options):
        try:
            client = Client()
            if check:
                found = client.sitemaps()
                self.stdout.write(self.style.SUCCESS(f"Connected to {client.site}. Submitted sitemaps: {len(found)}"))
                return
        except SearchConsoleError as exc:
            raise CommandError(str(exc))
        record = run(client, days=days, inspect=inspect)
        self.stdout.write(record.message)
        if not record.ok:
            raise CommandError("Some parts failed (see above).")
