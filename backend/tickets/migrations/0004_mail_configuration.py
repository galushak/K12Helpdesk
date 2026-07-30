import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("tickets", "0003_service_alerts_and_mail_delivery"),
    ]

    operations = [
        migrations.CreateModel(
            name="MailConfiguration",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("enabled", models.BooleanField(default=False)),
                ("mode", models.CharField(choices=[("gmail_smtp", "Gmail mailbox (app password)"), ("smtp_relay", "Google Workspace SMTP relay")], default="gmail_smtp", max_length=20)),
                ("host", models.CharField(default="smtp.gmail.com", max_length=160)),
                ("port", models.PositiveIntegerField(default=587)),
                ("use_tls", models.BooleanField(default=True)),
                ("username", models.EmailField(blank=True, max_length=254)),
                ("from_email", models.EmailField(default="helpdesk@wcsd.org", max_length=254)),
                ("reply_to_email", models.EmailField(default="helpdesk@wcsd.org", max_length=254)),
                ("encrypted_password", models.TextField(blank=True, editable=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("updated_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="helpdesk_mail_configuration_updates", to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "Email configuration", "verbose_name_plural": "Email configuration"},
        ),
    ]
