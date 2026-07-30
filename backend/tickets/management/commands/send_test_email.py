from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.core.exceptions import ValidationError

from tickets.mailing import send_configuration_test


class Command(BaseCommand):
    help = "Send one help-desk configuration test email."

    def add_arguments(self, parser):
        parser.add_argument("--to", required=True, help="Recipient email address")

    def handle(self, *args, **options):
        recipient = options["to"].strip().lower()
        try:
            validate_email(recipient)
        except ValidationError as error:
            raise CommandError("--to must be a valid email address") from error
        result = send_configuration_test(recipient)
        if not result["sent"]:
            raise CommandError(result.get("error") or result["reason"])
        self.stdout.write(self.style.SUCCESS(f"Test email sent to {recipient}"))
