import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from tickets.inbound_mail import poll_inbound_mail


class Command(BaseCommand):
    help = "Poll the configured Gmail inbox and import requester replies into tickets."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Check the inbox once and exit.")
        parser.add_argument("--interval", type=int, default=30, help="Seconds between inbox checks.")

    def handle(self, *args, **options):
        interval = max(10, options["interval"])
        while True:
            close_old_connections()
            try:
                result = poll_inbound_mail()
            except Exception as error:
                result = {"status": "error", "error": str(error)[:2000]}

            if result.get("imported") or result.get("status") not in {"ok", "disabled"}:
                self.stdout.write(str(result), ending="\n")
            if options["once"]:
                return
            time.sleep(interval)
