from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission


HELPDESK_ADMIN_GROUP = "Help Desk Administrators"
HELPDESK_TECHNICIAN_GROUP = "Help Desk Technicians"
HELPDESK_REQUESTER_GROUP = "Help Desk Requesters"
HELPDESK_REPORT_VIEWER_GROUP = "Help Desk Report Viewers"
HELPDESK_REQUEST_ON_BEHALF_GROUP = "Help Desk Request on Behalf"
HELPDESK_STAFF_GROUPS = (
    HELPDESK_ADMIN_GROUP,
    HELPDESK_TECHNICIAN_GROUP,
)
HELPDESK_SECURITY_GROUPS = (
    *HELPDESK_STAFF_GROUPS,
    HELPDESK_REQUESTER_GROUP,
    HELPDESK_REPORT_VIEWER_GROUP,
    HELPDESK_REQUEST_ON_BEHALF_GROUP,
)

TECHNICIAN_PERMISSION_CODENAMES = {
    "add_servicealert",
    "change_servicealert",
    "view_servicealert",
    "add_ticket",
    "change_ticket",
    "view_ticket",
    "add_ticketattachment",
    "view_ticketattachment",
    "add_ticketmessage",
    "view_ticketmessage",
    "view_building",
    "view_deviceoption",
    "view_issuedetail",
    "view_issuetype",
    "view_requesterprofile",
}

ADMIN_AUTH_PERMISSION_CODENAMES = {
    "add_user",
    "change_user",
    "view_user",
    "view_group",
}


def ensure_helpdesk_security_groups(**_kwargs):
    """Create or update the help desk's least-privilege security groups."""
    administrator_group, _ = Group.objects.get_or_create(name=HELPDESK_ADMIN_GROUP)
    technician_group, _ = Group.objects.get_or_create(name=HELPDESK_TECHNICIAN_GROUP)
    requester_group, _ = Group.objects.get_or_create(name=HELPDESK_REQUESTER_GROUP)
    report_viewer_group, _ = Group.objects.get_or_create(
        name=HELPDESK_REPORT_VIEWER_GROUP
    )
    request_on_behalf_group, _ = Group.objects.get_or_create(
        name=HELPDESK_REQUEST_ON_BEHALF_GROUP
    )

    application_permissions = Permission.objects.filter(
        content_type__app_label="tickets"
    ).exclude(codename__startswith="delete_")
    administrator_permissions = application_permissions | Permission.objects.filter(
        content_type__app_label="auth",
        codename__in=ADMIN_AUTH_PERMISSION_CODENAMES,
    )
    technician_permissions = Permission.objects.filter(
        content_type__app_label="tickets",
        codename__in=TECHNICIAN_PERMISSION_CODENAMES,
    )
    administrator_group.permissions.set(administrator_permissions.distinct())
    technician_group.permissions.set(technician_permissions)
    requester_group.permissions.clear()
    report_viewer_group.permissions.clear()
    request_on_behalf_group.permissions.clear()

    # Preserve existing technician accounts during the move from the is_staff flag.
    User = get_user_model()
    existing_staff = User.objects.filter(is_staff=True, is_superuser=False).exclude(
        groups__name__in=HELPDESK_STAFF_GROUPS
    )
    for user in existing_staff.iterator():
        user.groups.add(technician_group)


def is_helpdesk_administrator(user):
    return bool(
        user.is_authenticated
        and (
            user.is_superuser
            or user.groups.filter(name=HELPDESK_ADMIN_GROUP).exists()
        )
    )


def is_helpdesk_technician(user):
    return bool(
        user.is_authenticated
        and (
            user.is_superuser
            or user.groups.filter(name__in=HELPDESK_STAFF_GROUPS).exists()
        )
    )


def can_view_helpdesk_reports(user):
    return bool(
        user.is_authenticated
        and (
            user.is_superuser
            or user.groups.filter(
                name__in=(*HELPDESK_STAFF_GROUPS, HELPDESK_REPORT_VIEWER_GROUP)
            ).exists()
        )
    )


def can_submit_on_behalf(user):
    return bool(
        user.is_authenticated
        and (
            user.is_superuser
            or user.groups.filter(
                name__in=(*HELPDESK_STAFF_GROUPS, HELPDESK_REQUEST_ON_BEHALF_GROUP)
            ).exists()
        )
    )
