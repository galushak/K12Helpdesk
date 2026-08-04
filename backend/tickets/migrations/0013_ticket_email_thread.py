from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("tickets", "0012_ticket_read_state"),
    ]

    operations = [
        migrations.AddField(
            model_name="ticket",
            name="email_thread_last_message_id",
            field=models.CharField(blank=True, editable=False, max_length=255),
        ),
        migrations.AddField(
            model_name="ticket",
            name="email_thread_root_id",
            field=models.CharField(blank=True, editable=False, max_length=255),
        ),
    ]
