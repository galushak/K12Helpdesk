from django.db import migrations


GROUP_NAMES = [
    "Help Desk Report Viewers",
    "Help Desk Request on Behalf",
]


def create_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    for name in GROUP_NAMES:
        Group.objects.get_or_create(name=name)


def remove_groups(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Group.objects.filter(name__in=GROUP_NAMES).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("tickets", "0009_helpdesk_security_groups"),
    ]

    operations = [
        migrations.RunPython(create_groups, remove_groups),
    ]
