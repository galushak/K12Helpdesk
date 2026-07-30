from django.db import migrations


ADMINISTRATOR_GROUP = "Help Desk Administrators"
TECHNICIAN_GROUP = "Help Desk Technicians"


def create_security_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    User = apps.get_model("auth", "User")
    administrator_group, _ = Group.objects.get_or_create(name=ADMINISTRATOR_GROUP)
    technician_group, _ = Group.objects.get_or_create(name=TECHNICIAN_GROUP)
    for user in User.objects.filter(is_staff=True, is_superuser=False).iterator():
        if not user.groups.filter(pk=administrator_group.pk).exists():
            user.groups.add(technician_group)


def remove_security_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name__in=[ADMINISTRATOR_GROUP, TECHNICIAN_GROUP]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("tickets", "0008_accounts_attachments_and_submitter"),
    ]

    operations = [
        migrations.RunPython(create_security_groups, remove_security_groups),
    ]
