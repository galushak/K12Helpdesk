import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("tickets", "0004_mail_configuration"),
    ]

    operations = [
        migrations.AddField(
            model_name="mailconfiguration",
            name="public_portal_url",
            field=models.URLField(default="http://localhost:8788"),
        ),
        migrations.AddField(
            model_name="ticket",
            name="confirmation_email_error",
            field=models.TextField(blank=True, editable=False),
        ),
        migrations.AddField(
            model_name="ticket",
            name="confirmation_email_status",
            field=models.CharField(default="none", editable=False, max_length=16),
        ),
        migrations.AddField(
            model_name="ticket",
            name="confirmation_emailed_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        migrations.AddField(
            model_name="ticket",
            name="encrypted_guest_access_token",
            field=models.TextField(blank=True, editable=False),
        ),
        migrations.CreateModel(
            name="RequesterProfile",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("default_building", models.CharField(blank=True, max_length=120)),
                ("default_location", models.CharField(blank=True, max_length=120)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="helpdesk_profile", to=settings.AUTH_USER_MODEL)),
            ],
        ),
    ]
