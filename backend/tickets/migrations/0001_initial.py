from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Ticket",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=160)),
                ("requester_name", models.CharField(max_length=160)),
                ("requester_email", models.EmailField(db_index=True, max_length=254)),
                ("category", models.CharField(max_length=80)),
                ("symptom", models.CharField(blank=True, max_length=160)),
                ("details", models.TextField(blank=True)),
                ("building", models.CharField(max_length=120)),
                ("location", models.CharField(max_length=120)),
                ("impact", models.CharField(default="Individual", max_length=40)),
                ("status", models.CharField(choices=[("new", "New"), ("needs_attention", "Needs Attention"), ("in_progress", "In Progress"), ("waiting_requester", "Waiting on Requester"), ("waiting_vendor", "Waiting on Vendor"), ("resolved", "Resolved"), ("closed", "Closed")], db_index=True, default="new", max_length=32)),
                ("priority", models.CharField(choices=[("P1", "P1"), ("P2", "P2"), ("P3", "P3"), ("P4", "P4")], db_index=True, default="P3", max_length=2)),
                ("assignee_name", models.CharField(blank=True, max_length=160)),
                ("assignee_email", models.EmailField(blank=True, max_length=254)),
                ("channel", models.CharField(choices=[("portal", "Portal"), ("email", "Email"), ("technician", "Technician"), ("monitoring", "Monitoring")], default="portal", max_length=20)),
                ("device_type", models.CharField(blank=True, max_length=120)),
                ("asset_tag", models.CharField(blank=True, max_length=120)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["priority", "-updated_at"]},
        ),
        migrations.CreateModel(
            name="TicketMessage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("author_name", models.CharField(max_length=160)),
                ("author_email", models.EmailField(blank=True, max_length=254)),
                ("body", models.TextField()),
                ("visibility", models.CharField(choices=[("public", "Public"), ("internal", "Internal")], default="public", max_length=16)),
                ("direction", models.CharField(choices=[("inbound", "Inbound"), ("outbound", "Outbound"), ("system", "System")], default="inbound", max_length=16)),
                ("delivery_status", models.CharField(choices=[("none", "Not applicable"), ("pending", "Pending"), ("sent", "Sent"), ("failed", "Failed")], default="none", max_length=16)),
                ("external_message_id", models.CharField(blank=True, db_index=True, max_length=255)),
                ("in_reply_to", models.CharField(blank=True, max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("ticket", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="messages", to="tickets.ticket")),
            ],
            options={"ordering": ["created_at"]},
        ),
    ]

