from pathlib import Path

from django.core.files.base import ContentFile

from .models import TicketAttachment


MAX_ATTACHMENT_SIZE = 20 * 1024 * 1024
MAX_ATTACHMENTS_PER_REQUEST = 5
ALLOWED_ATTACHMENT_EXTENSIONS = {
    ".csv",
    ".doc",
    ".docx",
    ".gif",
    ".heic",
    ".jpeg",
    ".jpg",
    ".log",
    ".pdf",
    ".png",
    ".ppt",
    ".pptx",
    ".txt",
    ".webp",
    ".xls",
    ".xlsx",
}


def safe_attachment_name(filename):
    return Path(str(filename or "attachment")).name[:255]


def validate_attachment(filename, size):
    name = safe_attachment_name(filename)
    extension = Path(name).suffix.lower()
    if extension not in ALLOWED_ATTACHMENT_EXTENSIONS:
        raise ValueError("attachment_type_not_allowed")
    if size <= 0:
        raise ValueError("attachment_empty")
    if size > MAX_ATTACHMENT_SIZE:
        raise ValueError("attachment_too_large")
    return name


def save_uploaded_attachment(
    *,
    ticket,
    uploaded_file,
    uploaded_by_name,
    uploaded_by_email="",
    message=None,
):
    name = validate_attachment(uploaded_file.name, uploaded_file.size)
    return TicketAttachment.objects.create(
        ticket=ticket,
        message=message,
        file=uploaded_file,
        original_name=name,
        content_type=str(getattr(uploaded_file, "content_type", ""))[:160],
        size=uploaded_file.size,
        uploaded_by_name=uploaded_by_name,
        uploaded_by_email=uploaded_by_email,
    )


def save_email_attachment(
    *,
    ticket,
    message,
    filename,
    content_type,
    content,
    uploaded_by_name,
    uploaded_by_email,
):
    name = validate_attachment(filename, len(content))
    return TicketAttachment.objects.create(
        ticket=ticket,
        message=message,
        file=ContentFile(content, name=name),
        original_name=name,
        content_type=str(content_type or "")[:160],
        size=len(content),
        uploaded_by_name=uploaded_by_name,
        uploaded_by_email=uploaded_by_email,
    )
