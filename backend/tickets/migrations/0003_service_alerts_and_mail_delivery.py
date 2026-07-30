import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("tickets", "0002_requester_accounts_and_guest_access"),
    ]

    operations = [
        migrations.AddField(
            model_name="ticketmessage",
            name="delivery_error",
            field=models.TextField(blank=True),
        ),
        migrations.CreateModel(
            name="ServiceAlert",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=160)),
                ("message", models.TextField()),
                ("severity", models.CharField(choices=[("info", "Service notice"), ("warning", "Service issue"), ("outage", "Major outage"), ("maintenance", "Planned maintenance")], default="warning", max_length=20)),
                ("active", models.BooleanField(db_index=True, default=True)),
                ("starts_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("ends_at", models.DateTimeField(blank=True, null=True)),
                ("email_audience", models.CharField(choices=[("none", "Banner only"), ("registered", "Registered help-desk users"), ("open_tickets", "Requesters with open tickets"), ("all_contacts", "All known requesters")], default="none", max_length=20)),
                ("email_status", models.CharField(choices=[("not_requested", "Not requested"), ("sent", "Sent"), ("failed", "Failed")], default="not_requested", max_length=20)),
                ("email_recipient_count", models.PositiveIntegerField(default=0)),
                ("email_error", models.TextField(blank=True)),
                ("emailed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="helpdesk_service_alerts", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-active", "-starts_at", "-created_at"]},
        ),
    ]
