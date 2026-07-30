from django.apps import AppConfig


class TicketsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "tickets"

    def ready(self):
        from django.db.models.signals import post_migrate

        from .security import ensure_helpdesk_security_groups

        post_migrate.connect(
            ensure_helpdesk_security_groups,
            sender=self,
            dispatch_uid="tickets.ensure_helpdesk_security_groups",
        )
