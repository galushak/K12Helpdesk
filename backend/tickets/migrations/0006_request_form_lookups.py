import django.db.models.deletion
from django.db import migrations, models


ISSUE_TYPES = [
    (
        "Account & Login",
        False,
        ["Cannot sign in", "Account is locked", "Password reset", "Need access or permission", "Multi-factor authentication problem", "Other account issue"],
        [],
    ),
    (
        "Computer & Chromebook",
        True,
        ["Will not turn on", "Will not charge", "Screen or physical damage", "Running slowly or frozen", "Keyboard, mouse, or touchpad problem", "Other device problem"],
        ["My staff laptop", "Student Chromebook", "Classroom computer", "Other device"],
    ),
    (
        "Printing",
        True,
        ["Cannot print", "Paper jam", "Poor print quality", "Cannot scan", "Need a printer added", "Other printing problem"],
        ["Classroom or office printer", "Copier", "Label printer", "Other printer"],
    ),
    (
        "Classroom Technology",
        True,
        ["Projector shows no signal", "No classroom sound", "Document camera problem", "Interactive board problem", "Display or TV problem", "Other classroom technology"],
        ["Projector or display", "Classroom computer", "Document camera", "Sound system", "Interactive board", "Other classroom equipment"],
    ),
    (
        "Network & Wi-Fi",
        False,
        ["Cannot connect to Wi-Fi", "Internet is slow", "Connection keeps dropping", "Website is blocked", "Multiple people are offline", "Other network problem"],
        [],
    ),
    (
        "Software & Apps",
        False,
        ["Application will not open", "Application shows an error", "Need software installed", "Need access or a license", "Application needs an update", "Other application problem"],
        [],
    ),
    (
        "Other",
        False,
        ["General support request", "New equipment or access request", "Something is not working", "Not sure where this belongs"],
        [],
    ),
]


def seed_request_form(apps, schema_editor):
    Building = apps.get_model("tickets", "Building")
    IssueType = apps.get_model("tickets", "IssueType")
    IssueDetail = apps.get_model("tickets", "IssueDetail")
    DeviceOption = apps.get_model("tickets", "DeviceOption")

    for order, name in enumerate(
        ["High School", "Middle School", "Elementary School", "District Office", "Transportation", "Other"],
        start=1,
    ):
        Building.objects.get_or_create(name=name, defaults={"sort_order": order * 10})

    for type_order, (name, requires_device, details, devices) in enumerate(ISSUE_TYPES, start=1):
        issue_type, _ = IssueType.objects.get_or_create(
            name=name,
            defaults={"requires_device": requires_device, "sort_order": type_order * 10},
        )
        for detail_order, detail in enumerate(details, start=1):
            IssueDetail.objects.get_or_create(
                issue_type=issue_type,
                name=detail,
                defaults={"sort_order": detail_order * 10},
            )
        for device_order, device in enumerate(devices, start=1):
            DeviceOption.objects.get_or_create(
                issue_type=issue_type,
                name=device,
                defaults={"sort_order": device_order * 10},
            )


class Migration(migrations.Migration):
    dependencies = [("tickets", "0005_requester_profiles_and_ticket_email_links")]

    operations = [
        migrations.CreateModel(
            name="Building",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, unique=True)),
                ("active", models.BooleanField(default=True)),
                ("sort_order", models.PositiveIntegerField(default=100)),
            ],
            options={"ordering": ["sort_order", "name"], "verbose_name": "Building", "verbose_name_plural": "Buildings"},
        ),
        migrations.CreateModel(
            name="IssueType",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=80, unique=True)),
                ("active", models.BooleanField(default=True)),
                ("sort_order", models.PositiveIntegerField(default=100)),
                ("requires_device", models.BooleanField(default=False, help_text="Show the device and optional service-tag fields for this issue type.")),
            ],
            options={"ordering": ["sort_order", "name"], "verbose_name": "Issue type", "verbose_name_plural": "Issue types"},
        ),
        migrations.CreateModel(
            name="IssueDetail",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=160)),
                ("active", models.BooleanField(default=True)),
                ("sort_order", models.PositiveIntegerField(default=100)),
                ("issue_type", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="details", to="tickets.issuetype")),
            ],
            options={"ordering": ["sort_order", "name"], "verbose_name": "Issue detail", "verbose_name_plural": "Issue details"},
        ),
        migrations.CreateModel(
            name="DeviceOption",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120)),
                ("active", models.BooleanField(default=True)),
                ("sort_order", models.PositiveIntegerField(default=100)),
                ("issue_type", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="device_options", to="tickets.issuetype")),
            ],
            options={"ordering": ["sort_order", "name"], "verbose_name": "Device choice", "verbose_name_plural": "Device choices"},
        ),
        migrations.AddConstraint(model_name="issuedetail", constraint=models.UniqueConstraint(fields=("issue_type", "name"), name="unique_issue_detail_per_type")),
        migrations.AddConstraint(model_name="deviceoption", constraint=models.UniqueConstraint(fields=("issue_type", "name"), name="unique_device_option_per_type")),
        migrations.RunPython(seed_request_form, migrations.RunPython.noop),
    ]
