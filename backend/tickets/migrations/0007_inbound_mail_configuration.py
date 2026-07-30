from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tickets", "0006_request_form_lookups")]

    operations = [
        migrations.AddField(
            model_name="mailconfiguration",
            name="inbound_enabled",
            field=models.BooleanField(
                default=False,
                help_text=(
                    "Import requester replies from this Gmail inbox into ticket conversations. "
                    "Only messages from the ticket's requester address are accepted."
                ),
            ),
        ),
        migrations.AddField(
            model_name="mailconfiguration",
            name="imap_host",
            field=models.CharField(default="imap.gmail.com", max_length=160),
        ),
        migrations.AddField(
            model_name="mailconfiguration",
            name="imap_port",
            field=models.PositiveIntegerField(default=993),
        ),
        migrations.AddField(
            model_name="mailconfiguration",
            name="imap_use_ssl",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="mailconfiguration",
            name="imap_folder",
            field=models.CharField(default="INBOX", max_length=120),
        ),
        migrations.AddField(
            model_name="mailconfiguration",
            name="last_inbound_uid",
            field=models.PositiveBigIntegerField(default=0, editable=False),
        ),
        migrations.AddField(
            model_name="mailconfiguration",
            name="last_inbound_check",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        migrations.AddField(
            model_name="mailconfiguration",
            name="last_inbound_error",
            field=models.TextField(blank=True, editable=False),
        ),
    ]
