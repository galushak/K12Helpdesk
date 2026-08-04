import imaplib
import re
from datetime import timedelta
from email import policy
from email.parser import BytesParser
from email.utils import parseaddr
from html.parser import HTMLParser

from django.db import transaction
from django.utils import timezone

from .attachment_utils import MAX_ATTACHMENTS_PER_REQUEST, save_email_attachment
from .mailing import (
    mail_is_configured,
    send_assigned_technician_notification,
    send_ticket_reply,
)
from .models import MailConfiguration, Ticket, TicketMessage


TICKET_NUMBER_PATTERN = re.compile(r"\bWCSD-(\d+)\b", re.IGNORECASE)
QUOTED_REPLY_MARKERS = (
    re.compile(r"^On .+wrote:$", re.IGNORECASE),
    re.compile(r"^-{2,}\s*Original Message\s*-{2,}$", re.IGNORECASE),
    re.compile(r"^From:\s+.+", re.IGNORECASE),
)


class _HTMLTextExtractor(HTMLParser):
    block_tags = {"br", "div", "p", "li", "tr", "h1", "h2", "h3", "h4"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() in self.block_tags:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag.lower() in self.block_tags:
            self.parts.append("\n")

    def handle_data(self, data):
        self.parts.append(data)

    def text(self):
        return "".join(self.parts)


def _plain_message_body(message):
    body_part = message.get_body(preferencelist=("plain", "html"))
    if body_part is None:
        content = message.get_content()
        return content.decode(errors="replace") if isinstance(content, bytes) else str(content)

    content = body_part.get_content()
    if isinstance(content, bytes):
        content = content.decode(errors="replace")
    if body_part.get_content_type() == "text/html":
        parser = _HTMLTextExtractor()
        parser.feed(str(content))
        return parser.text()
    return str(content)


def _new_reply_text(raw_body):
    lines = raw_body.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    kept_lines = []
    for index, raw_line in enumerate(lines):
        line = raw_line.rstrip()
        stripped = line.strip()
        if stripped.startswith(">"):
            break
        if stripped.lower().startswith("on "):
            header_detected = any(
                re.match(
                    r"^On .+\bwrote:$",
                    " ".join(
                        candidate.strip()
                        for candidate in lines[index : index + line_count]
                    ),
                    re.IGNORECASE,
                )
                for line_count in range(1, min(4, len(lines) - index) + 1)
            )
            if header_detected:
                break
        if any(pattern.match(stripped) for pattern in QUOTED_REPLY_MARKERS):
            break
        kept_lines.append(line)

    while kept_lines and not kept_lines[-1].strip():
        kept_lines.pop()
    text = "\n".join(kept_lines).strip()
    return re.sub(r"\n{3,}", "\n\n", text)[:20000]


def import_inbound_reply(raw_message, *, mailbox_uid, folder="INBOX"):
    message = BytesParser(policy=policy.default).parsebytes(raw_message)
    subject = str(message.get("Subject", ""))
    number_match = TICKET_NUMBER_PATTERN.search(subject)
    if not number_match:
        return {"status": "ignored", "reason": "ticket_number_missing"}

    ticket_id = int(number_match.group(1)) - 1000
    if ticket_id <= 0:
        return {"status": "ignored", "reason": "ticket_not_found"}

    sender_email = parseaddr(str(message.get("From", "")))[1].strip().lower()
    external_message_id = str(message.get("Message-ID", "")).strip()
    if not external_message_id:
        external_message_id = f"imap:{folder}:{mailbox_uid}"
    in_reply_to = str(message.get("In-Reply-To", "")).strip()[:255]
    references = str(message.get("References", "")).split()

    with transaction.atomic():
        ticket = Ticket.objects.select_for_update().filter(pk=ticket_id).first()
        if ticket is None:
            return {"status": "ignored", "reason": "ticket_not_found"}
        requester_reply = sender_email == ticket.requester_email.strip().lower()
        technician_reply = bool(ticket.assignee_email) and (
            sender_email == ticket.assignee_email.strip().lower()
        )
        if not requester_reply and not technician_reply:
            return {"status": "ignored", "reason": "sender_mismatch"}
        if TicketMessage.objects.filter(external_message_id=external_message_id).exists():
            return {"status": "duplicate", "reason": "already_imported"}

        reply_text = _new_reply_text(_plain_message_body(message))
        if not reply_text:
            return {"status": "ignored", "reason": "empty_reply"}

        author_name = ticket.assignee_name if technician_reply else ticket.requester_name
        ticket_message = TicketMessage.objects.create(
            ticket=ticket,
            author_name=author_name,
            author_email=sender_email,
            body=reply_text,
            visibility=TicketMessage.Visibility.PUBLIC,
            direction=(
                TicketMessage.Direction.OUTBOUND
                if technician_reply
                else TicketMessage.Direction.INBOUND
            ),
            delivery_status=(
                TicketMessage.DeliveryStatus.PENDING
                if technician_reply and mail_is_configured()
                else TicketMessage.DeliveryStatus.NOT_APPLICABLE
            ),
            external_message_id=external_message_id,
            in_reply_to=in_reply_to,
        )
        for attachment_part in list(message.iter_attachments())[:MAX_ATTACHMENTS_PER_REQUEST]:
            filename = attachment_part.get_filename()
            content = attachment_part.get_payload(decode=True)
            if not filename or not content:
                continue
            try:
                save_email_attachment(
                    ticket=ticket,
                    message=ticket_message,
                    filename=filename,
                    content_type=attachment_part.get_content_type(),
                    content=content,
                    uploaded_by_name=author_name,
                    uploaded_by_email=sender_email,
                )
            except ValueError:
                continue
        update_fields = ["updated_at"]
        target_status = (
            Ticket.Status.IN_PROGRESS
            if technician_reply
            else Ticket.Status.NEEDS_ATTENTION
        )
        if ticket.status != target_status:
            ticket.status = target_status
            update_fields.append("status")
        if requester_reply:
            if not ticket.email_thread_root_id:
                ticket.email_thread_root_id = (
                    references[0]
                    if references
                    else in_reply_to or external_message_id
                )[:255]
                update_fields.append("email_thread_root_id")
            ticket.email_thread_last_message_id = external_message_id[:255]
            update_fields.append("email_thread_last_message_id")
        ticket.save(update_fields=update_fields)
    email_result = None
    if technician_reply:
        email_result = send_ticket_reply(ticket_message)
    else:
        email_result = send_assigned_technician_notification(
            ticket,
            "New message",
            f"{ticket.requester_name} wrote:\n\n{ticket_message.body}",
        )
    return {
        "status": "imported",
        "reason": "technician_reply" if technician_reply else "requester_reply",
        "ticket_id": ticket.id,
        "message_id": ticket_message.id,
        "email_result": email_result,
    }


def poll_inbound_mail(*, batch_size=100, lookback_days=14):
    configuration = MailConfiguration.objects.filter(pk=1).first()
    if not configuration or not configuration.enabled or not configuration.inbound_enabled:
        return {"status": "disabled", "checked": 0, "imported": 0, "ignored": 0, "duplicates": 0}
    if configuration.mode != MailConfiguration.Mode.GMAIL_SMTP:
        return {"status": "unsupported_mode", "checked": 0, "imported": 0, "ignored": 0, "duplicates": 0}

    password = configuration.get_password()
    if not configuration.username or not password:
        return {"status": "missing_credentials", "checked": 0, "imported": 0, "ignored": 0, "duplicates": 0}

    stats = {"status": "ok", "checked": 0, "imported": 0, "ignored": 0, "duplicates": 0}
    client = None
    last_completed_uid = configuration.last_inbound_uid
    try:
        if configuration.imap_use_ssl:
            client = imaplib.IMAP4_SSL(
                configuration.imap_host,
                configuration.imap_port,
                timeout=20,
            )
        else:
            client = imaplib.IMAP4(
                configuration.imap_host,
                configuration.imap_port,
                timeout=20,
            )
            client.starttls()
        client.login(configuration.username, password)
        status, _ = client.select(configuration.imap_folder, readonly=True)
        if status != "OK":
            raise RuntimeError(f"Could not open IMAP folder {configuration.imap_folder}.")

        if configuration.last_inbound_uid:
            status, data = client.uid(
                "search",
                None,
                "UID",
                f"{configuration.last_inbound_uid + 1}:*",
            )
        else:
            since = (timezone.localdate() - timedelta(days=lookback_days)).strftime("%d-%b-%Y")
            status, data = client.uid("search", None, "SINCE", since)
        if status != "OK":
            raise RuntimeError("Gmail did not return a valid IMAP search response.")

        uids = [int(uid) for uid in (data[0] or b"").split()][:batch_size]
        for uid in uids:
            fetch_status, payload = client.uid("fetch", str(uid), "(BODY.PEEK[])")
            if fetch_status != "OK":
                raise RuntimeError(f"Could not download IMAP message UID {uid}.")
            raw_message = next(
                (
                    item[1]
                    for item in payload
                    if isinstance(item, tuple) and len(item) > 1 and isinstance(item[1], bytes)
                ),
                None,
            )
            if raw_message is None:
                raise RuntimeError(f"Gmail returned an empty message for IMAP UID {uid}.")
            result = import_inbound_reply(
                raw_message,
                mailbox_uid=uid,
                folder=configuration.imap_folder,
            )
            stats["checked"] += 1
            if result["status"] == "imported":
                stats["imported"] += 1
            elif result["status"] == "duplicate":
                stats["duplicates"] += 1
            else:
                stats["ignored"] += 1
            last_completed_uid = uid

        configuration.last_inbound_uid = last_completed_uid
        configuration.last_inbound_check = timezone.now()
        configuration.last_inbound_error = ""
        configuration.save(
            update_fields=[
                "last_inbound_uid",
                "last_inbound_check",
                "last_inbound_error",
                "updated_at",
            ]
        )
        return stats
    except Exception as error:
        configuration.last_inbound_uid = last_completed_uid
        configuration.last_inbound_check = timezone.now()
        configuration.last_inbound_error = str(error)[:2000]
        configuration.save(
            update_fields=[
                "last_inbound_uid",
                "last_inbound_check",
                "last_inbound_error",
                "updated_at",
            ]
        )
        return {**stats, "status": "error", "error": str(error)[:2000]}
    finally:
        if client is not None:
            try:
                client.logout()
            except Exception:
                pass
