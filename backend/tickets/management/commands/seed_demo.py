from django.core.management.base import BaseCommand

from tickets.models import Ticket, TicketMessage


class Command(BaseCommand):
    help = "Seed a small, idempotent ticket set for prototype API testing."

    def handle(self, *args, **options):
        examples = [
            {
                "title": "Projector shows no signal",
                "requester_name": "Jamie Reed",
                "requester_email": "jreed@wcsd.org",
                "category": "Classroom Technology",
                "symptom": "Projector shows no signal",
                "details": "The projector turns on but reports No Signal.",
                "building": "High School",
                "location": "Room 214",
                "impact": "Classroom",
                "priority": Ticket.Priority.P2,
                "device_type": "Projector or display",
            },
            {
                "title": "Cannot sign in to PowerSchool",
                "requester_name": "Lisa Morgan",
                "requester_email": "lmorgan@wcsd.org",
                "category": "Account & Login",
                "symptom": "Cannot sign in",
                "details": "PowerSchool says the account is locked.",
                "building": "Middle School",
                "location": "Main Office",
                "impact": "Individual",
                "priority": Ticket.Priority.P3,
            },
        ]

        created_count = 0
        for example in examples:
            ticket, created = Ticket.objects.get_or_create(
                requester_email=example["requester_email"],
                title=example["title"],
                defaults=example,
            )
            if created:
                created_count += 1
                TicketMessage.objects.create(
                    ticket=ticket,
                    author_name=ticket.requester_name,
                    author_email=ticket.requester_email,
                    body=ticket.details,
                    visibility=TicketMessage.Visibility.PUBLIC,
                    direction=TicketMessage.Direction.INBOUND,
                )

        self.stdout.write(self.style.SUCCESS(f"Demo ticket seed complete ({created_count} created)."))

