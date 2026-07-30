from django.db import migrations


REQUESTER_GROUP = "Help Desk Requesters"


def create_requester_group(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.get_or_create(name=REQUESTER_GROUP)


def remove_requester_group(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name=REQUESTER_GROUP).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("tickets", "0010_reporting_and_request_groups"),
    ]

    operations = [
        migrations.RunPython(create_requester_group, remove_requester_group),
    ]
