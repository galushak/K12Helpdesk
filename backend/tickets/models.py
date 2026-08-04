import base64
import hashlib
import os
import uuid
from pathlib import Path

from django.conf import settings
from django.db import models
from django.utils import timezone
from cryptography.fernet import Fernet, InvalidToken


def _secret_cipher():
    configured_key = os.environ.get("MAIL_CREDENTIAL_KEY", "").strip().encode("ascii")
    key = configured_key or base64.urlsafe_b64encode(
        hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    )
    return Fernet(key)


def encrypt_secret(value):
    return _secret_cipher().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(value):
    if not value:
        return ""
    try:
        return _secret_cipher().decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeEncodeError):
        return ""


class Ticket(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        NEEDS_ATTENTION = "needs_attention", "Needs Attention"
        IN_PROGRESS = "in_progress", "In Progress"
        WAITING_REQUESTER = "waiting_requester", "Waiting on Requester"
        WAITING_VENDOR = "waiting_vendor", "Waiting on Vendor"
        RESOLVED = "resolved", "Resolved"
        CLOSED = "closed", "Closed"

    class Priority(models.TextChoices):
        P1 = "P1", "P1"
        P2 = "P2", "P2"
        P3 = "P3", "P3"
        P4 = "P4", "P4"

    class Channel(models.TextChoices):
        PORTAL = "portal", "Portal"
        EMAIL = "email", "Email"
        TECHNICIAN = "technician", "Technician"
        MONITORING = "monitoring", "Monitoring"

    title = models.CharField(max_length=160)
    requester_name = models.CharField(max_length=160)
    requester_email = models.EmailField(db_index=True)
    requester_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="helpdesk_tickets",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    submitted_by_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="helpdesk_tickets_submitted_for_others",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    source_ip_hash = models.CharField(max_length=64, blank=True, db_index=True, editable=False)
    guest_access_token_hash = models.CharField(max_length=64, blank=True, editable=False)
    encrypted_guest_access_token = models.TextField(blank=True, editable=False)
    category = models.CharField(max_length=80)
    symptom = models.CharField(max_length=160, blank=True)
    details = models.TextField(blank=True)
    building = models.CharField(max_length=120)
    location = models.CharField(max_length=120)
    impact = models.CharField(max_length=40, default="Individual")
    status = models.CharField(max_length=32, choices=Status.choices, default=Status.NEW, db_index=True)
    priority = models.CharField(max_length=2, choices=Priority.choices, default=Priority.P3, db_index=True)
    assignee_name = models.CharField(max_length=160, blank=True)
    assignee_email = models.EmailField(blank=True)
    channel = models.CharField(max_length=20, choices=Channel.choices, default=Channel.PORTAL)
    device_type = models.CharField(max_length=120, blank=True)
    asset_tag = models.CharField(max_length=120, blank=True)
    confirmation_email_status = models.CharField(max_length=16, default="none", editable=False)
    confirmation_email_error = models.TextField(blank=True, editable=False)
    confirmation_emailed_at = models.DateTimeField(null=True, blank=True, editable=False)
    email_thread_root_id = models.CharField(max_length=255, blank=True, editable=False)
    email_thread_last_message_id = models.CharField(max_length=255, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["priority", "-updated_at"]

    @property
    def number(self):
        return f"WCSD-{1000 + self.pk:04d}" if self.pk else "WCSD-PENDING"

    def __str__(self):
        return f"{self.number} {self.title}"

    def set_guest_access_token(self, token):
        self.guest_access_token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        self.encrypted_guest_access_token = encrypt_secret(token)

    def get_guest_access_token(self):
        return decrypt_secret(self.encrypted_guest_access_token)


class RequesterProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        related_name="helpdesk_profile",
        on_delete=models.CASCADE,
    )
    default_building = models.CharField(max_length=120, blank=True)
    default_location = models.CharField(max_length=120, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Help desk profile for {self.user}"


class EmailVerificationChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=160)
    password_hash = models.CharField(max_length=256)
    code_hash = models.CharField(max_length=256)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    send_count = models.PositiveSmallIntegerField(default=0)
    window_started_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Account verification"
        verbose_name_plural = "Account verifications"

    def __str__(self):
        return f"Verification for {self.email}"


def ticket_attachment_path(instance, filename):
    extension = Path(filename).suffix.lower()[:12]
    return f"tickets/{instance.ticket_id}/{uuid.uuid4().hex}{extension}"


class TicketAttachment(models.Model):
    ticket = models.ForeignKey(Ticket, related_name="attachments", on_delete=models.CASCADE)
    message = models.ForeignKey(
        "TicketMessage",
        related_name="attachments",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
    )
    file = models.FileField(upload_to=ticket_attachment_path)
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=160, blank=True)
    size = models.PositiveBigIntegerField(default=0)
    uploaded_by_name = models.CharField(max_length=160)
    uploaded_by_email = models.EmailField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.ticket.number}: {self.original_name}"


class Building(models.Model):
    name = models.CharField(max_length=120, unique=True)
    active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=100)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "Building"
        verbose_name_plural = "Buildings"

    def __str__(self):
        return self.name


class IssueType(models.Model):
    name = models.CharField(max_length=80, unique=True)
    active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=100)
    requires_device = models.BooleanField(
        default=False,
        help_text="Show the device and optional service-tag fields for this issue type.",
    )

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "Issue type"
        verbose_name_plural = "Issue types"

    def __str__(self):
        return self.name


class IssueDetail(models.Model):
    issue_type = models.ForeignKey(
        IssueType,
        related_name="details",
        on_delete=models.CASCADE,
    )
    name = models.CharField(max_length=160)
    active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=100)

    class Meta:
        ordering = ["sort_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["issue_type", "name"],
                name="unique_issue_detail_per_type",
            )
        ]
        verbose_name = "Issue detail"
        verbose_name_plural = "Issue details"

    def __str__(self):
        return f"{self.issue_type}: {self.name}"


class DeviceOption(models.Model):
    issue_type = models.ForeignKey(
        IssueType,
        related_name="device_options",
        on_delete=models.CASCADE,
    )
    name = models.CharField(max_length=120)
    active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=100)

    class Meta:
        ordering = ["sort_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["issue_type", "name"],
                name="unique_device_option_per_type",
            )
        ]
        verbose_name = "Device choice"
        verbose_name_plural = "Device choices"

    def __str__(self):
        return f"{self.issue_type}: {self.name}"


class TicketMessage(models.Model):
    class Visibility(models.TextChoices):
        PUBLIC = "public", "Public"
        INTERNAL = "internal", "Internal"

    class Direction(models.TextChoices):
        INBOUND = "inbound", "Inbound"
        OUTBOUND = "outbound", "Outbound"
        SYSTEM = "system", "System"

    class DeliveryStatus(models.TextChoices):
        NOT_APPLICABLE = "none", "Not applicable"
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    ticket = models.ForeignKey(Ticket, related_name="messages", on_delete=models.CASCADE)
    author_name = models.CharField(max_length=160)
    author_email = models.EmailField(blank=True)
    body = models.TextField()
    visibility = models.CharField(max_length=16, choices=Visibility.choices, default=Visibility.PUBLIC)
    direction = models.CharField(max_length=16, choices=Direction.choices, default=Direction.INBOUND)
    delivery_status = models.CharField(max_length=16, choices=DeliveryStatus.choices, default=DeliveryStatus.NOT_APPLICABLE)
    external_message_id = models.CharField(max_length=255, blank=True, db_index=True)
    in_reply_to = models.CharField(max_length=255, blank=True)
    delivery_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.ticket.number}: {self.author_name}"


class TicketReadState(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="helpdesk_ticket_read_states",
        on_delete=models.CASCADE,
    )
    ticket = models.ForeignKey(
        Ticket,
        related_name="read_states",
        on_delete=models.CASCADE,
    )
    last_read_at = models.DateTimeField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "ticket"],
                name="unique_helpdesk_ticket_read_state",
            )
        ]

    def __str__(self):
        return f"{self.user}: {self.ticket.number} read at {self.last_read_at}"


class ServiceAlert(models.Model):
    class Severity(models.TextChoices):
        INFO = "info", "Service notice"
        WARNING = "warning", "Service issue"
        OUTAGE = "outage", "Major outage"
        MAINTENANCE = "maintenance", "Planned maintenance"

    class EmailAudience(models.TextChoices):
        NONE = "none", "Banner only"
        REGISTERED = "registered", "Registered help-desk users"
        OPEN_TICKETS = "open_tickets", "Requesters with open tickets"
        ALL_CONTACTS = "all_contacts", "All known requesters"

    class EmailStatus(models.TextChoices):
        NOT_REQUESTED = "not_requested", "Not requested"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    title = models.CharField(max_length=160)
    message = models.TextField()
    severity = models.CharField(max_length=20, choices=Severity.choices, default=Severity.WARNING)
    active = models.BooleanField(default=True, db_index=True)
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True, blank=True)
    email_audience = models.CharField(max_length=20, choices=EmailAudience.choices, default=EmailAudience.NONE)
    email_status = models.CharField(max_length=20, choices=EmailStatus.choices, default=EmailStatus.NOT_REQUESTED)
    email_recipient_count = models.PositiveIntegerField(default=0)
    email_error = models.TextField(blank=True)
    emailed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="helpdesk_service_alerts",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-active", "-starts_at", "-created_at"]

    def __str__(self):
        return self.title


class MailConfiguration(models.Model):
    class Mode(models.TextChoices):
        GMAIL_SMTP = "gmail_smtp", "Gmail mailbox (app password)"
        SMTP_RELAY = "smtp_relay", "Google Workspace SMTP relay"

    enabled = models.BooleanField(default=False)
    mode = models.CharField(max_length=20, choices=Mode.choices, default=Mode.GMAIL_SMTP)
    host = models.CharField(max_length=160, default="smtp.gmail.com")
    port = models.PositiveIntegerField(default=587)
    use_tls = models.BooleanField(default=True)
    username = models.EmailField(blank=True)
    from_email = models.EmailField(default="helpdesk@wcsd.org")
    reply_to_email = models.EmailField(default="helpdesk@wcsd.org")
    public_portal_url = models.URLField(default="http://localhost:8788")
    technician_portal_url = models.URLField(default="http://localhost:8789")
    inbound_enabled = models.BooleanField(
        default=False,
        help_text=(
            "Import requester replies from this Gmail inbox into ticket conversations. "
            "Only messages from the ticket's requester address are accepted."
        ),
    )
    imap_host = models.CharField(max_length=160, default="imap.gmail.com")
    imap_port = models.PositiveIntegerField(default=993)
    imap_use_ssl = models.BooleanField(default=True)
    imap_folder = models.CharField(max_length=120, default="INBOX")
    last_inbound_uid = models.PositiveBigIntegerField(default=0, editable=False)
    last_inbound_check = models.DateTimeField(null=True, blank=True, editable=False)
    last_inbound_error = models.TextField(blank=True, editable=False)
    encrypted_password = models.TextField(blank=True, editable=False)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="helpdesk_mail_configuration_updates",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Email configuration"
        verbose_name_plural = "Email configuration"

    @staticmethod
    def _cipher():
        return _secret_cipher()

    def set_password(self, password):
        self.encrypted_password = encrypt_secret(password)

    def get_password(self):
        return decrypt_secret(self.encrypted_password)

    @property
    def password_is_set(self):
        return bool(self.encrypted_password and self.get_password())

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        self.enabled = False
        self.encrypted_password = ""
        self.save(update_fields=["enabled", "encrypted_password", "updated_at"])

    def __str__(self):
        return "Help desk email"
