from itertools import islice
from html import escape
from urllib.parse import urlencode
import secrets
from email.utils import formataddr, make_msgid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import EmailMessage, EmailMultiAlternatives, get_connection
from django.db import OperationalError, ProgrammingError
from django.db.models import Q
from django.utils import timezone

from .models import MailConfiguration, ServiceAlert, Ticket, TicketMessage
from .security import HELPDESK_STAFF_GROUPS


User = get_user_model()


def effective_mail_configuration():
    """Return runtime mail settings, preferring the GUI singleton when it exists."""
    try:
        saved = MailConfiguration.objects.filter(pk=1).first()
    except (OperationalError, ProgrammingError):
        saved = None

    if saved:
        password = saved.get_password()
        required_values_present = bool(saved.host and saved.from_email)
        if saved.mode == MailConfiguration.Mode.GMAIL_SMTP:
            required_values_present = bool(
                required_values_present and saved.username and password
            )
        return {
            "enabled": bool(saved.enabled and required_values_present),
            "requested_enabled": saved.enabled,
            "mode": saved.mode,
            "host": saved.host,
            "port": saved.port,
            "use_tls": saved.use_tls,
            "use_ssl": False,
            "username": saved.username,
            "password": password,
            "from_email": saved.from_email,
            "reply_to_email": saved.reply_to_email or saved.from_email,
            "public_portal_url": saved.public_portal_url.rstrip("/"),
            "technician_portal_url": saved.technician_portal_url.rstrip("/"),
            "inbound_enabled": saved.inbound_enabled,
            "source": "gui",
        }

    mode = settings.TICKET_MAIL_MODE
    if mode == "gmail_smtp":
        configured = bool(settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD)
    elif mode == "smtp_relay":
        configured = bool(settings.EMAIL_HOST and settings.HELPDESK_FROM_EMAIL)
    else:
        configured = False
    return {
        "enabled": configured,
        "requested_enabled": mode != "disabled",
        "mode": mode,
        "host": settings.EMAIL_HOST,
        "port": settings.EMAIL_PORT,
        "use_tls": settings.EMAIL_USE_TLS,
        "use_ssl": settings.EMAIL_USE_SSL,
        "username": settings.EMAIL_HOST_USER,
        "password": settings.EMAIL_HOST_PASSWORD,
        "from_email": settings.HELPDESK_FROM_EMAIL,
        "reply_to_email": settings.HELPDESK_REPLY_TO_EMAIL,
        "public_portal_url": settings.PUBLIC_STAFF_PORTAL_URL,
        "technician_portal_url": settings.PUBLIC_TECHNICIAN_PORTAL_URL,
        "inbound_enabled": False,
        "source": "environment",
    }


def mail_is_configured():
    return effective_mail_configuration()["enabled"]


def mail_configuration_summary():
    configuration = effective_mail_configuration()
    return {
        "enabled": configuration["enabled"],
        "requested_enabled": configuration["requested_enabled"],
        "mode": configuration["mode"],
        "from_email": configuration["from_email"],
        "smtp_host": configuration["host"] if configuration["enabled"] else "",
        "inbound_enabled": bool(configuration["enabled"] and configuration["inbound_enabled"]),
        "source": configuration["source"],
    }


def _mail_connection(configuration):
    return get_connection(
        backend=settings.EMAIL_BACKEND,
        host=configuration["host"],
        port=configuration["port"],
        username=configuration["username"] or None,
        password=configuration["password"] or None,
        use_tls=configuration["use_tls"],
        use_ssl=configuration["use_ssl"],
        timeout=settings.EMAIL_TIMEOUT,
        fail_silently=False,
    )


def _sender_address(configuration, display_name="WCSD IT Help Desk"):
    safe_name = " ".join(str(display_name).replace("\r", " ").replace("\n", " ").split())
    return formataddr((safe_name, configuration["from_email"]))


def _new_ticket_message_id(ticket, configuration):
    domain = configuration["from_email"].partition("@")[2] or None
    return make_msgid(idstring=f"ticket-{ticket.pk}", domain=domain)


def _ticket_thread_parent(ticket):
    if ticket.email_thread_last_message_id:
        return ticket.email_thread_last_message_id
    return (
        ticket.messages.filter(
            visibility=TicketMessage.Visibility.PUBLIC,
            direction=TicketMessage.Direction.INBOUND,
            author_email__iexact=ticket.requester_email,
        )
        .exclude(external_message_id="")
        .order_by("-created_at")
        .values_list("external_message_id", flat=True)
        .first()
        or ""
    )


def _ticket_email_headers(ticket, configuration):
    message_id = _new_ticket_message_id(ticket, configuration)
    parent_id = _ticket_thread_parent(ticket)
    root_id = ticket.email_thread_root_id or parent_id
    headers = {"Message-ID": message_id}
    if parent_id:
        headers["In-Reply-To"] = parent_id
        references = [value for value in (root_id, parent_id) if value]
        headers["References"] = " ".join(dict.fromkeys(references))
    return headers, message_id, parent_id, root_id


def _save_ticket_thread_delivery(ticket, message_id, root_id):
    ticket.email_thread_root_id = root_id or message_id
    ticket.email_thread_last_message_id = message_id
    ticket.save(
        update_fields=[
            "email_thread_root_id",
            "email_thread_last_message_id",
            "updated_at",
        ]
    )


def send_configuration_test(recipient):
    configuration = effective_mail_configuration()
    if not configuration["enabled"]:
        return {
            "sent": False,
            "reason": "mail_not_configured",
            "error": "Email delivery is disabled or incomplete.",
        }
    try:
        with _mail_connection(configuration) as connection:
            message = EmailMessage(
                subject="WCSD Help Desk email test",
                body=(
                    "This is a successful outbound email test from the WCSD IT Help Desk.\n\n"
                    f"Sender: {configuration['from_email']}"
                ),
                from_email=_sender_address(configuration),
                to=[recipient],
                reply_to=[configuration["reply_to_email"]],
                connection=connection,
            )
            message.send(fail_silently=False)
    except Exception as error:
        return {"sent": False, "reason": "delivery_failed", "error": str(error)[:2000]}
    return {"sent": True, "reason": "sent", "error": ""}


def send_account_verification_code(recipient, name, code):
    configuration = effective_mail_configuration()
    if not configuration["enabled"]:
        return {
            "sent": False,
            "reason": "mail_not_configured",
            "error": "Email delivery is disabled or incomplete.",
        }
    try:
        with _mail_connection(configuration) as connection:
            message = EmailMultiAlternatives(
                subject="Your WCSD Help Desk verification code",
                body=(
                    f"Hello {name},\n\n"
                    f"Your WCSD Help Desk verification code is: {code}\n\n"
                    "This code expires in 10 minutes. If you did not request an account, "
                    "you can ignore this email."
                ),
                from_email=_sender_address(configuration),
                to=[recipient],
                reply_to=[configuration["reply_to_email"]],
                connection=connection,
            )
            message.attach_alternative(
                (
                    "<!doctype html><html><body style=\"font-family:Arial,sans-serif;color:#173042\">"
                    f"<p>Hello {escape(name)},</p>"
                    "<p>Your WCSD Help Desk verification code is:</p>"
                    f"<p style=\"font-size:30px;font-weight:800;letter-spacing:8px\">{escape(code)}</p>"
                    "<p>This code expires in 10 minutes. If you did not request an account, you can ignore this email.</p>"
                    "</body></html>"
                ),
                "text/html",
            )
            message.send(fail_silently=False)
    except Exception as error:
        return {"sent": False, "reason": "delivery_failed", "error": str(error)[:2000]}
    return {"sent": True, "reason": "sent", "error": ""}


def send_assigned_technician_notification(ticket, event_label, detail):
    """Notify the currently assigned technician without exposing requester access tokens."""
    if not ticket.assignee_email:
        return {"sent": False, "reason": "unassigned"}
    configuration = effective_mail_configuration()
    if not configuration["enabled"]:
        return {"sent": False, "reason": "mail_not_configured"}

    view_url = f"{configuration['technician_portal_url'].rstrip('/')}?ticket={ticket.pk}"
    subject = (
        f"New message on ticket {ticket.number}: {ticket.title}"
        if event_label == "New message"
        else f"[{ticket.number}] {event_label}: {ticket.title}"
    )
    body = (
        f"Hello {ticket.assignee_name or 'Technician'},\n\n"
        f"{detail}\n\n"
        f"Requester: {ticket.requester_name} ({ticket.requester_email})\n"
        f"Location: {ticket.building} - {ticket.location}\n"
        f"Status: {ticket.get_status_display()}\n\n"
        f"Open ticket: {view_url}\n"
    )
    html_body = f"""<!doctype html>
<html><body style="margin:0;background:#f3f7f6;font-family:Arial,sans-serif;color:#173042">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f3f7f6;padding:28px 12px">
    <tr><td align="center"><table role="presentation" width="600" cellspacing="0" cellpadding="0" style="max-width:600px;width:100%;background:#fff;border:1px solid #d7e3df;border-radius:14px;overflow:hidden">
      <tr><td style="background:#123c52;padding:20px 28px;color:#fff;font-weight:700;font-size:18px">WCSD IT Help Desk</td></tr>
      <tr><td style="padding:30px 28px">
        <div style="color:#08715f;font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase">{escape(event_label)}</div>
        <h1 style="margin:8px 0 12px;font-size:24px;color:#102d3d">{escape(ticket.number)} - {escape(ticket.title)}</h1>
        <p style="font-size:15px;line-height:1.6;white-space:pre-wrap">{escape(detail)}</p>
        <p style="font-size:14px;line-height:1.7;color:#405865"><strong>{escape(ticket.requester_name)}</strong><br>{escape(ticket.building)} - {escape(ticket.location)}<br>Status: {escape(ticket.get_status_display())}</p>
        <a href="{escape(view_url, quote=True)}" style="display:inline-block;padding:13px 20px;background:#08715f;color:#fff;text-decoration:none;border-radius:8px;font-weight:700">Open in technician portal</a>
      </td></tr>
    </table></td></tr>
  </table>
</body></html>"""
    try:
        with _mail_connection(configuration) as connection:
            email = EmailMultiAlternatives(
                subject=subject,
                body=body,
                from_email=_sender_address(configuration),
                to=[ticket.assignee_email],
                reply_to=[configuration["reply_to_email"]],
                connection=connection,
            )
            email.attach_alternative(html_body, "text/html")
            email.send(fail_silently=False)
    except Exception as error:
        return {
            "sent": False,
            "reason": "delivery_failed",
            "error": str(error)[:2000],
        }
    return {"sent": True, "reason": "sent"}


def new_ticket_notification_recipients(ticket):
    if ticket.assignee_email:
        return [ticket.assignee_email.strip().lower()]
    return sorted(
        {
            email.strip().lower()
            for email in User.objects.filter(is_active=True)
            .filter(Q(is_superuser=True) | Q(groups__name__in=HELPDESK_STAFF_GROUPS))
            .exclude(email="")
            .values_list("email", flat=True)
            .distinct()
            if email and email.strip()
        }
    )


def send_new_ticket_notification(ticket):
    recipients = new_ticket_notification_recipients(ticket)
    if not recipients:
        return {"sent": False, "reason": "no_technician_recipients", "recipient_count": 0}
    configuration = effective_mail_configuration()
    if not configuration["enabled"]:
        return {"sent": False, "reason": "mail_not_configured", "recipient_count": 0}

    view_url = f"{configuration['technician_portal_url'].rstrip('/')}?ticket={ticket.pk}"
    subject = f"New ticket {ticket.number} — {ticket.building}"
    body = (
        f"{ticket.building} has a new IT ticket.\n\n"
        f"{ticket.number}: {ticket.title}\n"
        f"Requester: {ticket.requester_name} ({ticket.requester_email})\n"
        f"Location: {ticket.building} - {ticket.location}\n"
        f"Issue type: {ticket.category}\n"
        f"Priority: {ticket.priority}\n\n"
        f"{ticket.details or ticket.symptom}\n\n"
        f"Open ticket: {view_url}\n"
    )
    html_body = f"""<!doctype html>
<html><body style="margin:0;background:#f3f7f6;font-family:Arial,sans-serif;color:#173042">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f3f7f6;padding:28px 12px">
    <tr><td align="center"><table role="presentation" width="600" cellspacing="0" cellpadding="0" style="max-width:600px;width:100%;background:#fff;border:1px solid #d7e3df;border-radius:14px;overflow:hidden">
      <tr><td style="background:#123c52;padding:20px 28px;color:#fff;font-weight:700;font-size:18px">WCSD IT Help Desk</td></tr>
      <tr><td style="padding:30px 28px">
        <div style="color:#08715f;font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase">New ticket</div>
        <h1 style="margin:8px 0 12px;font-size:24px;color:#102d3d">{escape(ticket.number)} — {escape(ticket.building)}</h1>
        <p style="font-size:17px;line-height:1.5;font-weight:700">{escape(ticket.title)}</p>
        <p style="font-size:14px;line-height:1.7;color:#405865"><strong>{escape(ticket.requester_name)}</strong> ({escape(ticket.requester_email)})<br>{escape(ticket.building)} — {escape(ticket.location)}<br>{escape(ticket.category)} · Priority {escape(ticket.priority)}</p>
        <p style="font-size:14px;line-height:1.6;white-space:pre-wrap">{escape(ticket.details or ticket.symptom)}</p>
        <a href="{escape(view_url, quote=True)}" style="display:inline-block;padding:13px 20px;background:#08715f;color:#fff;text-decoration:none;border-radius:8px;font-weight:700">Open ticket</a>
      </td></tr>
    </table></td></tr>
  </table>
</body></html>"""
    try:
        with _mail_connection(configuration) as connection:
            email = EmailMultiAlternatives(
                subject=subject,
                body=body,
                from_email=_sender_address(configuration),
                bcc=recipients,
                reply_to=[configuration["reply_to_email"]],
                connection=connection,
            )
            email.attach_alternative(html_body, "text/html")
            email.send(fail_silently=False)
    except Exception as error:
        return {
            "sent": False,
            "reason": "delivery_failed",
            "recipient_count": 0,
            "error": str(error)[:2000],
        }
    return {"sent": True, "reason": "sent", "recipient_count": len(recipients)}


def _ticket_view_url(ticket, configuration, guest_token=""):
    base_url = configuration["public_portal_url"].rstrip("/")
    token = guest_token or ticket.get_guest_access_token()
    if not token:
        token = secrets.token_urlsafe(24)
        ticket.set_guest_access_token(token)
        ticket.save(
            update_fields=[
                "guest_access_token_hash",
                "encrypted_guest_access_token",
                "updated_at",
            ]
        )
    # The bearer token stays in the URL fragment, which browsers do not send in HTTP requests.
    return f"{base_url}/#{urlencode({'ticket': ticket.pk, 'token': token})}"


def _ticket_email_html(
    label,
    heading,
    message_html,
    ticket,
    view_url,
    reply_by_email=False,
):
    footer_text = (
        "Reply to this email to add a message to the ticket conversation. "
        if reply_by_email
        else "Use the View ticket button to add a message. "
    )
    return f"""<!doctype html>
<html><body style="margin:0;background:#f3f7f6;font-family:Arial,sans-serif;color:#173042">
  <div style="display:none;max-height:0;overflow:hidden">{escape(label)} — {escape(ticket.number)}</div>
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f3f7f6;padding:28px 12px">
    <tr><td align="center">
      <table role="presentation" width="600" cellspacing="0" cellpadding="0" style="max-width:600px;width:100%;background:#ffffff;border:1px solid #d7e3df;border-radius:14px;overflow:hidden">
        <tr><td style="background:#123c52;padding:20px 28px;color:#ffffff;font-weight:700;font-size:18px">WCSD IT Help Desk</td></tr>
        <tr><td style="padding:30px 28px">
          <div style="color:#08715f;font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase">{escape(label)}</div>
          <h1 style="margin:8px 0 12px;font-size:25px;line-height:1.25;color:#102d3d">{escape(heading)}</h1>
          <div style="font-size:15px;line-height:1.6;color:#405865">{message_html}</div>
          <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:24px 0;background:#f6f9f8;border:1px solid #dce7e3;border-radius:10px">
            <tr><td style="padding:16px 18px;font-size:14px;line-height:1.7">
              <strong>{escape(ticket.number)} · {escape(ticket.title)}</strong><br>
              <span style="color:#60727c">{escape(ticket.building)} · {escape(ticket.location)}<br>Status: {escape(ticket.get_status_display())}</span>
            </td></tr>
          </table>
          <a href="{escape(view_url, quote=True)}" style="display:inline-block;padding:13px 20px;background:#08715f;color:#ffffff;text-decoration:none;border-radius:8px;font-weight:700">View ticket</a>
          <p style="margin:22px 0 0;font-size:12px;line-height:1.5;color:#71818a">{escape(footer_text)}This link provides access to the request; please do not forward it.</p>
        </td></tr>
      </table>
    </td></tr>
  </table>
</body></html>"""


def send_ticket_confirmation(ticket, guest_token=""):
    configuration = effective_mail_configuration()
    if not configuration["enabled"]:
        ticket.confirmation_email_status = "not_configured"
        ticket.confirmation_email_error = "Gmail/SMTP delivery is not configured."
        ticket.save(
            update_fields=[
                "confirmation_email_status",
                "confirmation_email_error",
                "updated_at",
            ]
        )
        return {"sent": False, "reason": "mail_not_configured"}

    view_url = _ticket_view_url(ticket, configuration, guest_token)
    subject = f"[{ticket.number}] Request received: {ticket.title}"
    plain_body = (
        f"Hello {ticket.requester_name},\n\n"
        "Thank you for your submission. A technician will be in touch shortly.\n\n"
        f"Ticket: {ticket.number}\n"
        f"Request: {ticket.title}\n"
        f"Location: {ticket.building} · {ticket.location}\n\n"
        f"View ticket: {view_url}\n"
    )
    if configuration["inbound_enabled"]:
        plain_body += "\nReply to this email to add information to the ticket conversation.\n"
    html_body = _ticket_email_html(
        "Request received",
        "Thank you for your submission",
        "<p style=\"margin:0\">A technician will be in touch shortly. You can use the button below to view updates or add information.</p>",
        ticket,
        view_url,
        configuration["inbound_enabled"],
    )
    headers, message_id, _, root_id = _ticket_email_headers(ticket, configuration)
    try:
        with _mail_connection(configuration) as connection:
            email = EmailMultiAlternatives(
                subject=subject,
                body=plain_body,
                from_email=_sender_address(configuration),
                to=[ticket.requester_email],
                reply_to=[configuration["reply_to_email"]],
                connection=connection,
                headers=headers,
            )
            email.attach_alternative(html_body, "text/html")
            email.send(fail_silently=False)
    except Exception as error:
        ticket.confirmation_email_status = "failed"
        ticket.confirmation_email_error = str(error)[:2000]
        ticket.save(
            update_fields=[
                "confirmation_email_status",
                "confirmation_email_error",
                "updated_at",
            ]
        )
        return {"sent": False, "reason": "delivery_failed", "error": str(error)[:2000]}

    ticket.confirmation_email_status = "sent"
    ticket.confirmation_email_error = ""
    ticket.confirmation_emailed_at = timezone.now()
    ticket.email_thread_root_id = root_id or message_id
    ticket.email_thread_last_message_id = message_id
    ticket.save(
        update_fields=[
            "confirmation_email_status",
            "confirmation_email_error",
            "confirmation_emailed_at",
            "email_thread_root_id",
            "email_thread_last_message_id",
            "updated_at",
        ]
    )
    return {"sent": True, "reason": "sent"}


def _batches(values, size):
    iterator = iter(values)
    while batch := list(islice(iterator, size)):
        yield batch


def _registered_addresses():
    return (
        User.objects.filter(is_active=True, is_staff=False, is_superuser=False)
        .exclude(email="")
        .values_list("email", flat=True)
    )


def _open_ticket_addresses():
    return (
        Ticket.objects.exclude(status__in=[Ticket.Status.RESOLVED, Ticket.Status.CLOSED])
        .exclude(requester_email="")
        .values_list("requester_email", flat=True)
    )


def service_alert_recipients(alert):
    if alert.email_audience == ServiceAlert.EmailAudience.NONE:
        return []
    addresses = set()
    if alert.email_audience in [
        ServiceAlert.EmailAudience.REGISTERED,
        ServiceAlert.EmailAudience.ALL_CONTACTS,
    ]:
        addresses.update(_registered_addresses())
    if alert.email_audience in [
        ServiceAlert.EmailAudience.OPEN_TICKETS,
        ServiceAlert.EmailAudience.ALL_CONTACTS,
    ]:
        addresses.update(_open_ticket_addresses())
    return sorted({str(address).strip().lower() for address in addresses if address})


def send_service_alert(alert):
    configuration = effective_mail_configuration()
    recipients = service_alert_recipients(alert)
    if not recipients:
        alert.email_status = ServiceAlert.EmailStatus.NOT_REQUESTED
        alert.email_recipient_count = 0
        alert.email_error = ""
        alert.save(update_fields=["email_status", "email_recipient_count", "email_error", "updated_at"])
        return {"sent": False, "recipient_count": 0, "reason": "no_recipients"}
    if not configuration["enabled"]:
        alert.email_status = ServiceAlert.EmailStatus.FAILED
        alert.email_recipient_count = 0
        alert.email_error = "Gmail/SMTP delivery is not configured."
        alert.save(update_fields=["email_status", "email_recipient_count", "email_error", "updated_at"])
        return {"sent": False, "recipient_count": 0, "reason": "mail_not_configured"}

    subject = f"[WCSD Service Alert] {alert.title}"
    severity = alert.get_severity_display()
    body = (
        f"{severity}\n\n"
        f"{alert.title}\n\n"
        f"{alert.message}\n\n"
        "This message was sent by the WCSD IT Help Desk."
    )
    sent_count = 0
    try:
        with _mail_connection(configuration) as connection:
            for recipient_batch in _batches(recipients, settings.HELPDESK_EMAIL_BATCH_SIZE):
                message = EmailMessage(
                    subject=subject,
                    body=body,
                    from_email=_sender_address(configuration),
                    bcc=recipient_batch,
                    reply_to=[configuration["reply_to_email"]],
                    connection=connection,
                )
                message.send(fail_silently=False)
                sent_count += len(recipient_batch)
    except Exception as error:
        alert.email_status = ServiceAlert.EmailStatus.FAILED
        alert.email_recipient_count = sent_count
        alert.email_error = str(error)[:2000]
        alert.save(update_fields=["email_status", "email_recipient_count", "email_error", "updated_at"])
        return {"sent": False, "recipient_count": sent_count, "reason": "delivery_failed"}

    alert.email_status = ServiceAlert.EmailStatus.SENT
    alert.email_recipient_count = sent_count
    alert.email_error = ""
    alert.emailed_at = timezone.now()
    alert.save(
        update_fields=[
            "email_status",
            "email_recipient_count",
            "email_error",
            "emailed_at",
            "updated_at",
        ]
    )
    return {"sent": True, "recipient_count": sent_count, "reason": "sent"}


def send_ticket_reply(ticket_message):
    if ticket_message.visibility != TicketMessage.Visibility.PUBLIC:
        return {"sent": False, "reason": "internal_note"}
    configuration = effective_mail_configuration()
    if not configuration["enabled"]:
        ticket_message.delivery_status = TicketMessage.DeliveryStatus.NOT_APPLICABLE
        ticket_message.delivery_error = "Gmail/SMTP delivery is not configured."
        ticket_message.save(update_fields=["delivery_status", "delivery_error"])
        return {"sent": False, "reason": "mail_not_configured"}

    ticket = ticket_message.ticket
    view_url = _ticket_view_url(ticket, configuration)
    subject = f"[{ticket.number}] {ticket.title}"
    assigned_summary = (
        f"{ticket.assignee_name} is assigned to this ticket."
        if ticket.assignee_name
        else "A technician has not been assigned yet."
    )
    reply_instruction = (
        "Reply to this email to add a message to the ticket conversation."
        if configuration["inbound_enabled"]
        else "Use the View ticket button to add a message to the ticket conversation."
    )
    body = (
        f"Hello {ticket.requester_name},\n\n"
        f"{ticket_message.author_name} from WCSD IT replied:\n\n"
        f"{ticket_message.body}\n\n"
        f"{assigned_summary}\n"
        f"Status: {ticket.get_status_display()}\n\n"
        f"Ticket: {ticket.number}\n\n"
        f"View ticket: {view_url}\n\n"
        f"{reply_instruction}"
    )
    html_body = _ticket_email_html(
        "Technician reply",
        f"{ticket_message.author_name} replied",
        (
            f"<p style=\"margin:0 0 16px\">Hello {escape(ticket.requester_name)},</p>"
            f"<p style=\"margin:0 0 16px\"><strong>{escape(ticket_message.author_name)}</strong> from WCSD IT replied:</p>"
            f"<p style=\"margin:0;white-space:pre-wrap\">{escape(ticket_message.body)}</p>"
            f"<p style=\"margin:18px 0 0\"><strong>{escape(assigned_summary)}</strong></p>"
        ),
        ticket,
        view_url,
        configuration["inbound_enabled"],
    )
    headers, message_id, parent_id, root_id = _ticket_email_headers(
        ticket,
        configuration,
    )
    try:
        with _mail_connection(configuration) as connection:
            email = EmailMultiAlternatives(
                subject=subject,
                body=body,
                from_email=_sender_address(
                    configuration,
                    f"{ticket_message.author_name} via WCSD IT Help Desk",
                ),
                to=[ticket.requester_email],
                reply_to=[configuration["reply_to_email"]],
                connection=connection,
                headers=headers,
            )
            email.attach_alternative(html_body, "text/html")
            email.send(fail_silently=False)
    except Exception as error:
        ticket_message.delivery_status = TicketMessage.DeliveryStatus.FAILED
        ticket_message.delivery_error = str(error)[:2000]
        ticket_message.save(update_fields=["delivery_status", "delivery_error"])
        return {"sent": False, "reason": "delivery_failed"}

    ticket_message.delivery_status = TicketMessage.DeliveryStatus.SENT
    ticket_message.delivery_error = ""
    ticket_message.in_reply_to = parent_id
    ticket_message.save(
        update_fields=["delivery_status", "delivery_error", "in_reply_to"]
    )
    _save_ticket_thread_delivery(ticket, message_id, root_id)
    return {"sent": True, "reason": "sent"}


def send_ticket_status_update(ticket_message):
    configuration = effective_mail_configuration()
    if not configuration["enabled"]:
        ticket_message.delivery_status = TicketMessage.DeliveryStatus.NOT_APPLICABLE
        ticket_message.delivery_error = "Gmail/SMTP delivery is not configured."
        ticket_message.save(update_fields=["delivery_status", "delivery_error"])
        return {"sent": False, "reason": "mail_not_configured"}

    ticket = ticket_message.ticket
    view_url = _ticket_view_url(ticket, configuration)
    subject = f"[{ticket.number}] Ticket update: {ticket.get_status_display()}"
    body = (
        f"Hello {ticket.requester_name},\n\n"
        f"{ticket_message.body}\n\n"
        f"Ticket: {ticket.number} — {ticket.title}\n"
        f"Status: {ticket.get_status_display()}\n"
        f"Assigned technician: {ticket.assignee_name or 'Unassigned'}\n\n"
        f"View ticket: {view_url}\n"
    )
    if configuration["inbound_enabled"]:
        body += "\nReply to this email to add a message to the ticket conversation.\n"
    html_body = _ticket_email_html(
        "Ticket update",
        f"{ticket.number} is now {ticket.get_status_display()}",
        f"<p style=\"margin:0;white-space:pre-wrap\">{escape(ticket_message.body)}</p>",
        ticket,
        view_url,
        configuration["inbound_enabled"],
    )
    headers, message_id, parent_id, root_id = _ticket_email_headers(
        ticket,
        configuration,
    )
    try:
        with _mail_connection(configuration) as connection:
            email = EmailMultiAlternatives(
                subject=subject,
                body=body,
                from_email=_sender_address(
                    configuration,
                    f"{ticket_message.author_name} via WCSD IT Help Desk",
                ),
                to=[ticket.requester_email],
                reply_to=[configuration["reply_to_email"]],
                connection=connection,
                headers=headers,
            )
            email.attach_alternative(html_body, "text/html")
            email.send(fail_silently=False)
    except Exception as error:
        ticket_message.delivery_status = TicketMessage.DeliveryStatus.FAILED
        ticket_message.delivery_error = str(error)[:2000]
        ticket_message.save(update_fields=["delivery_status", "delivery_error"])
        return {"sent": False, "reason": "delivery_failed", "error": str(error)[:2000]}

    ticket_message.delivery_status = TicketMessage.DeliveryStatus.SENT
    ticket_message.delivery_error = ""
    ticket_message.in_reply_to = parent_id
    ticket_message.save(
        update_fields=["delivery_status", "delivery_error", "in_reply_to"]
    )
    _save_ticket_thread_delivery(ticket, message_id, root_id)
    return {"sent": True, "reason": "sent"}
