from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.models import Group

from .mailing import send_configuration_test
from .models import (
    Building,
    DeviceOption,
    EmailVerificationChallenge,
    IssueDetail,
    IssueType,
    MailConfiguration,
    RequesterProfile,
    ServiceAlert,
    Ticket,
    TicketAttachment,
    TicketMessage,
)
from .security import (
    HELPDESK_ADMIN_GROUP,
    HELPDESK_REPORT_VIEWER_GROUP,
    HELPDESK_REQUESTER_GROUP,
    HELPDESK_REQUEST_ON_BEHALF_GROUP,
    HELPDESK_SECURITY_GROUPS,
    HELPDESK_STAFF_GROUPS,
    HELPDESK_TECHNICIAN_GROUP,
)


User = get_user_model()

admin.site.site_header = "WCSD IT Help Desk Administration"
admin.site.site_title = "WCSD Help Desk Admin"
admin.site.index_title = "Help desk setup"


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = ("name", "active", "sort_order")
    list_editable = ("active", "sort_order")
    list_filter = ("active",)
    search_fields = ("name",)
    ordering = ("sort_order", "name")


class IssueDetailInline(admin.TabularInline):
    model = IssueDetail
    extra = 1
    fields = ("name", "active", "sort_order")
    ordering = ("sort_order", "name")
    verbose_name_plural = "Issue details shown in Step 1"


class DeviceOptionInline(admin.TabularInline):
    model = DeviceOption
    extra = 1
    fields = ("name", "active", "sort_order")
    ordering = ("sort_order", "name")
    verbose_name_plural = "Device choices shown conditionally in Step 2"


@admin.register(IssueType)
class IssueTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "active", "requires_device", "sort_order")
    list_editable = ("active", "requires_device", "sort_order")
    list_filter = ("active", "requires_device")
    search_fields = ("name", "details__name", "device_options__name")
    ordering = ("sort_order", "name")
    inlines = (IssueDetailInline, DeviceOptionInline)
    fieldsets = (
        (
            "Issue type",
            {
                "fields": ("name", "active", "sort_order"),
                "description": "This is the first choice requesters see in Step 1.",
            },
        ),
        (
            "Conditional device question",
            {
                "fields": ("requires_device",),
                "description": "Enable this to show Which device? under Step 2 for this issue type.",
            },
        ),
    )


class TicketMessageInline(admin.TabularInline):
    model = TicketMessage
    extra = 0
    readonly_fields = ("created_at", "delivery_status", "delivery_error", "external_message_id")


class TicketAttachmentInline(admin.TabularInline):
    model = TicketAttachment
    extra = 0
    readonly_fields = (
        "original_name",
        "content_type",
        "size",
        "uploaded_by_name",
        "uploaded_by_email",
        "created_at",
    )
    fields = readonly_fields
    can_delete = False


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("number", "title", "requester_name", "building", "priority", "status", "assignee_name", "updated_at")
    list_filter = ("status", "priority", "category", "building", "channel")
    search_fields = ("title", "requester_name", "requester_email", "location", "details", "asset_tag")
    inlines = (TicketMessageInline, TicketAttachmentInline)
    readonly_fields = (
        "created_at",
        "updated_at",
        "guest_access_token_hash",
        "confirmation_email_status",
        "confirmation_email_error",
        "confirmation_emailed_at",
    )
    date_hierarchy = "created_at"


@admin.register(EmailVerificationChallenge)
class EmailVerificationChallengeAdmin(admin.ModelAdmin):
    list_display = ("email", "name", "expires_at", "attempts", "send_count", "updated_at")
    search_fields = ("email", "name")
    readonly_fields = (
        "email",
        "name",
        "expires_at",
        "attempts",
        "send_count",
        "window_started_at",
        "created_at",
        "updated_at",
    )
    exclude = ("password_hash", "code_hash")
    actions = None

    def has_add_permission(self, request):
        return False


@admin.register(TicketAttachment)
class TicketAttachmentAdmin(admin.ModelAdmin):
    list_display = ("original_name", "ticket", "size", "uploaded_by_name", "created_at")
    search_fields = ("original_name", "ticket__title", "uploaded_by_name", "uploaded_by_email")
    readonly_fields = (
        "ticket",
        "message",
        "file",
        "original_name",
        "content_type",
        "size",
        "uploaded_by_name",
        "uploaded_by_email",
        "created_at",
    )

    def has_add_permission(self, request):
        return False


@admin.register(TicketMessage)
class TicketMessageAdmin(admin.ModelAdmin):
    list_display = ("ticket", "author_name", "visibility", "direction", "delivery_status", "created_at")
    list_filter = ("visibility", "direction", "delivery_status")
    search_fields = ("ticket__title", "author_name", "author_email", "body", "external_message_id")
    readonly_fields = ("created_at",)


@admin.register(ServiceAlert)
class ServiceAlertAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "severity",
        "active",
        "email_audience",
        "email_status",
        "email_recipient_count",
        "starts_at",
        "ends_at",
    )
    list_filter = ("active", "severity", "email_audience", "email_status")
    search_fields = ("title", "message", "created_by__email")
    readonly_fields = (
        "email_status",
        "email_recipient_count",
        "email_error",
        "emailed_at",
        "created_at",
        "updated_at",
    )
    date_hierarchy = "starts_at"


class MailConfigurationForm(forms.ModelForm):
    app_password = forms.CharField(
        required=False,
        label="Gmail app password / relay password",
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "new-password"}),
        help_text=(
            "Enter a new credential or leave blank to keep the saved one. "
            "It is encrypted at rest and will not be displayed again."
        ),
    )
    clear_password = forms.BooleanField(
        required=False,
        label="Remove the saved credential",
    )

    class Meta:
        model = MailConfiguration
        exclude = ("encrypted_password", "updated_by")

    def clean(self):
        cleaned = super().clean()
        enabled = cleaned.get("enabled")
        mode = cleaned.get("mode")
        has_password = bool(cleaned.get("app_password")) or (
            self.instance.password_is_set and not cleaned.get("clear_password")
        )
        if enabled and mode == MailConfiguration.Mode.GMAIL_SMTP:
            if not cleaned.get("username"):
                self.add_error("username", "A Gmail mailbox address is required.")
            if not has_password:
                self.add_error("app_password", "A Gmail app password is required.")
        if cleaned.get("inbound_enabled") and mode != MailConfiguration.Mode.GMAIL_SMTP:
            self.add_error(
                "inbound_enabled",
                "Inbound reply import requires the Gmail mailbox mode.",
            )
        if enabled and not cleaned.get("from_email"):
            self.add_error("from_email", "A sender address is required.")
        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=False)
        if self.cleaned_data.get("clear_password"):
            instance.encrypted_password = ""
        elif self.cleaned_data.get("app_password"):
            instance.set_password(self.cleaned_data["app_password"].replace(" ", ""))
        if commit:
            instance.save()
            self.save_m2m()
        return instance


@admin.register(MailConfiguration)
class MailConfigurationAdmin(admin.ModelAdmin):
    form = MailConfigurationForm
    list_display = (
        "delivery_status",
        "mode",
        "from_email",
        "host",
        "inbound_status",
        "credential_status",
        "updated_at",
    )
    readonly_fields = (
        "credential_status",
        "last_inbound_uid",
        "last_inbound_check",
        "last_inbound_error",
        "updated_by",
        "created_at",
        "updated_at",
    )
    actions = ("send_test_message",)
    fieldsets = (
        (
            "Delivery",
            {
                "fields": (
                    "enabled",
                    "mode",
                    "from_email",
                    "reply_to_email",
                    "public_portal_url",
                    "technician_portal_url",
                )
            },
        ),
        ("SMTP connection", {"fields": ("host", "port", "use_tls", "username")}),
        (
            "Replies into ticket conversations",
            {
                "fields": (
                    "inbound_enabled",
                    "imap_host",
                    "imap_port",
                    "imap_use_ssl",
                    "imap_folder",
                    "last_inbound_check",
                    "last_inbound_error",
                    "last_inbound_uid",
                ),
                "description": (
                    "Uses the saved Gmail mailbox and app password. The importer checks for "
                    "a WCSD ticket number in the subject and verifies the requester address."
                ),
            },
        ),
        ("Credential", {"fields": ("credential_status", "app_password", "clear_password")}),
        ("Audit", {"fields": ("updated_by", "created_at", "updated_at"), "classes": ("collapse",)}),
    )

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not MailConfiguration.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)

    @admin.display(description="Delivery", boolean=True, ordering="enabled")
    def delivery_status(self, configuration):
        return configuration.enabled

    @admin.display(description="Saved credential", boolean=True)
    def credential_status(self, configuration):
        return configuration.password_is_set

    @admin.display(description="Inbound replies", boolean=True, ordering="inbound_enabled")
    def inbound_status(self, configuration):
        return configuration.inbound_enabled

    @admin.action(description="Send a test email to the configured mailbox")
    def send_test_message(self, request, queryset):
        configuration = queryset.first()
        if not configuration:
            self.message_user(request, "Select the email configuration first.", messages.WARNING)
            return
        recipient = configuration.username or configuration.from_email
        result = send_configuration_test(recipient)
        if result["sent"]:
            self.message_user(request, f"Test email sent to {recipient}.", messages.SUCCESS)
        else:
            self.message_user(
                request,
                f"Test email failed: {result.get('error') or result['reason']}",
                messages.ERROR,
            )


try:
    admin.site.unregister(User)
except admin.sites.NotRegistered:
    pass


class RequesterProfileInline(admin.StackedInline):
    model = RequesterProfile
    extra = 1
    max_num = 1
    fields = ("default_building", "default_location", "updated_at")
    readonly_fields = ("updated_at",)


@admin.register(User)
class WCSDUserAdmin(UserAdmin):
    inlines = (RequesterProfileInline,)
    list_display = (
        "username",
        "email",
        "display_name",
        "helpdesk_role",
        "is_active",
        "last_login",
    )
    list_filter = ("groups", "is_active", "is_staff", "is_superuser", "date_joined")
    search_fields = ("username", "email", "first_name", "last_name")
    ordering = ("email", "username")

    @admin.display(description="Name")
    def display_name(self, user):
        return user.get_full_name() or "-"

    @admin.display(description="Help desk role", ordering="is_staff")
    def helpdesk_role(self, user):
        if user.is_superuser:
            return "Global admin"
        group_names = set(user.groups.values_list("name", flat=True))
        if HELPDESK_ADMIN_GROUP in group_names:
            return "Help desk administrator"
        if HELPDESK_TECHNICIAN_GROUP in group_names:
            return "Technician"
        if HELPDESK_REPORT_VIEWER_GROUP in group_names:
            return "Report viewer"
        if (
            HELPDESK_REQUESTER_GROUP in group_names
            and HELPDESK_REQUEST_ON_BEHALF_GROUP in group_names
        ):
            return "Requester + request on behalf"
        if HELPDESK_REQUESTER_GROUP in group_names:
            return "Requester"
        if HELPDESK_REQUEST_ON_BEHALF_GROUP in group_names:
            return "Request on behalf (missing requester)"
        return "No help desk role"

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))
        if not request.user.is_superuser:
            readonly.extend(["is_staff", "is_superuser", "user_permissions"])
        return tuple(dict.fromkeys(readonly))

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        if not request.user.is_superuser and "groups" in form.base_fields:
            form.base_fields["groups"].queryset = Group.objects.filter(
                name__in=HELPDESK_SECURITY_GROUPS
            )
        return form

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.is_superuser and not request.user.is_superuser:
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.is_superuser:
            return False
        return super().has_delete_permission(request, obj)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        user = form.instance
        if user.is_superuser:
            return
        should_be_staff = user.groups.filter(name__in=HELPDESK_STAFF_GROUPS).exists()
        if user.is_staff != should_be_staff:
            user.is_staff = should_be_staff
            user.save(update_fields=["is_staff"])
