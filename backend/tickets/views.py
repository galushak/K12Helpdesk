import csv
import hashlib
import hmac
import json
import secrets
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.models import Group
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import connection, transaction
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods

from .mailing import (
    mail_configuration_summary,
    mail_is_configured,
    send_assigned_technician_notification,
    send_new_ticket_notification,
    send_service_alert,
    send_account_verification_code,
    send_ticket_confirmation,
    send_ticket_reply,
    send_ticket_status_update,
)
from .models import (
    Building,
    EmailVerificationChallenge,
    IssueType,
    RequesterProfile,
    ServiceAlert,
    Ticket,
    TicketAttachment,
    TicketMessage,
    TicketReadState,
)
from .attachment_utils import (
    MAX_ATTACHMENTS_PER_REQUEST,
    save_uploaded_attachment,
    validate_attachment,
)
from .security import (
    HELPDESK_REPORT_VIEWER_GROUP,
    HELPDESK_REQUESTER_GROUP,
    HELPDESK_STAFF_GROUPS,
    can_submit_on_behalf,
    can_view_helpdesk_reports,
    is_helpdesk_administrator,
    is_helpdesk_technician,
)


User = get_user_model()


def read_json(request):
    try:
        return json.loads(request.body or b"{}")
    except json.JSONDecodeError as error:
        raise ValueError("Request body must be valid JSON.") from error


def normalized_email(value):
    return str(value or "").strip().lower()


def user_role(user):
    if not user.is_authenticated:
        return "guest"
    if user.is_superuser:
        return "global_admin"
    if is_helpdesk_administrator(user):
        return "helpdesk_admin"
    if is_helpdesk_technician(user):
        return "technician"
    if user.groups.filter(name=HELPDESK_REPORT_VIEWER_GROUP).exists():
        return "report_viewer"
    return "requester"


def is_technician(user):
    return is_helpdesk_technician(user)


def is_technician_request(request):
    return is_technician(request.user) and request.headers.get("X-Portal-Mode") == "tech"


def display_name(user):
    return user.get_full_name().strip() or user.email or user.get_username()


def request_ip_hash(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    address = forwarded.split(",", 1)[0].strip() or request.META.get("REMOTE_ADDR", "")
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        address.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def is_staff_email(email):
    required_domain = settings.SELF_SERVICE_EMAIL_DOMAIN
    if not required_domain:
        return True
    _, separator, domain = normalized_email(email).rpartition("@")
    return bool(separator and domain == required_domain.lower())


def serialize_user(user):
    if not user.is_authenticated:
        return {
            "authenticated": False,
            "role": "guest",
            "capabilities": {
                "submit_for_others": False,
                "view_reports": False,
            },
        }
    profile = RequesterProfile.objects.filter(user=user).first()
    return {
        "authenticated": True,
        "id": user.id,
        "name": display_name(user),
        "email": user.email,
        "role": user_role(user),
        "building": profile.default_building if profile else "",
        "location": profile.default_location if profile else "",
        "capabilities": {
            "submit_for_others": can_submit_on_behalf(user),
            "view_reports": can_view_helpdesk_reports(user),
        },
    }


def priority_for_impact(impact):
    return {
        "Building": Ticket.Priority.P1,
        "Classroom": Ticket.Priority.P2,
        "Several people": Ticket.Priority.P2,
        "Individual": Ticket.Priority.P3,
    }.get(impact, Ticket.Priority.P3)


def self_service_password_errors(password):
    errors = []
    if len(password) < 8:
        errors.append("Use at least 8 characters.")
    if not any(character.isupper() for character in password):
        errors.append("Add at least one uppercase letter.")
    if not any(character.isdigit() for character in password):
        errors.append("Add at least one number.")
    if not any(not character.isalnum() for character in password):
        errors.append("Add at least one special character.")
    return errors


def token_digest(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def request_guest_token(request):
    return request.headers.get("X-Guest-Token", "") or request.GET.get("token", "")


def ticket_access(ticket, request):
    if is_technician_request(request):
        return "technician"
    if request.user.is_authenticated and ticket.requester_user_id == request.user.id:
        return "requester"
    if request.user.is_authenticated and ticket.submitted_by_user_id == request.user.id:
        return "submitter"
    guest_token = request_guest_token(request)
    if ticket.guest_access_token_hash and guest_token:
        supplied = token_digest(guest_token)
        if secrets.compare_digest(ticket.guest_access_token_hash, supplied):
            return "guest"
    return None


def serialize_message(message):
    return {
        "id": message.id,
        "author_name": message.author_name,
        "author_email": message.author_email,
        "body": message.body,
        "visibility": message.visibility,
        "direction": message.direction,
        "delivery_status": message.delivery_status,
        "delivery_error": message.delivery_error,
        "created_at": message.created_at.isoformat(),
    }


def serialize_attachment(attachment):
    return {
        "id": attachment.id,
        "name": attachment.original_name,
        "content_type": attachment.content_type,
        "size": attachment.size,
        "uploaded_by": attachment.uploaded_by_name,
        "created_at": attachment.created_at.isoformat(),
        "download_url": f"/api/attachments/{attachment.id}/",
    }


def serialize_alert(alert, include_admin=False):
    data = {
        "id": alert.id,
        "title": alert.title,
        "message": alert.message,
        "severity": alert.severity,
        "severity_label": alert.get_severity_display(),
        "active": alert.active,
        "starts_at": alert.starts_at.isoformat(),
        "ends_at": alert.ends_at.isoformat() if alert.ends_at else None,
        "created_at": alert.created_at.isoformat(),
    }
    if include_admin:
        data.update(
            {
                "email_audience": alert.email_audience,
                "email_audience_label": alert.get_email_audience_display(),
                "email_status": alert.email_status,
                "email_status_label": alert.get_email_status_display(),
                "email_recipient_count": alert.email_recipient_count,
                "email_error": alert.email_error,
                "emailed_at": alert.emailed_at.isoformat() if alert.emailed_at else None,
                "created_by": display_name(alert.created_by) if alert.created_by else "System",
            }
        )
    return data


def serialize_ticket(ticket, include_messages=False, include_internal=False):
    data = {
        "id": ticket.id,
        "number": ticket.number,
        "title": ticket.title,
        "requester": {"name": ticket.requester_name, "email": ticket.requester_email},
        "requester_type": "account" if ticket.requester_user_id else "guest",
        "category": ticket.category,
        "symptom": ticket.symptom,
        "details": ticket.details,
        "building": ticket.building,
        "location": ticket.location,
        "impact": ticket.impact,
        "status": ticket.status,
        "status_label": ticket.get_status_display(),
        "priority": ticket.priority,
        "assignee": {"name": ticket.assignee_name, "email": ticket.assignee_email},
        "submitted_by": (
            {
                "name": display_name(ticket.submitted_by_user),
                "email": ticket.submitted_by_user.email,
            }
            if ticket.submitted_by_user_id
            else None
        ),
        "channel": ticket.channel,
        "device_type": ticket.device_type,
        "asset_tag": ticket.asset_tag,
        "created_at": ticket.created_at.isoformat(),
        "updated_at": ticket.updated_at.isoformat(),
        "unread_message_count": getattr(ticket, "unread_message_count", 0),
        "attachments": [
            serialize_attachment(attachment) for attachment in ticket.attachments.all()
        ],
    }
    if include_messages:
        messages = ticket.messages.all()
        if not include_internal:
            messages = messages.exclude(visibility=TicketMessage.Visibility.INTERNAL)
        data["messages"] = [serialize_message(message) for message in messages]
    return data


def annotate_unread_message_counts(tickets, user):
    ticket_ids = [ticket.id for ticket in tickets]
    read_at_by_ticket = {
        state.ticket_id: state.last_read_at
        for state in TicketReadState.objects.filter(
            user=user,
            ticket_id__in=ticket_ids,
        )
    }
    for ticket in tickets:
        inbound_messages = [
            message
            for message in ticket.messages.all()
            if message.visibility == TicketMessage.Visibility.PUBLIC
            and message.direction == TicketMessage.Direction.INBOUND
        ]
        last_read_at = read_at_by_ticket.get(ticket.id)
        ticket.unread_message_count = (
            sum(message.created_at > last_read_at for message in inbound_messages)
            if last_read_at
            else max(0, len(inbound_messages) - 1)
        )


def mark_ticket_messages_read(ticket, user):
    latest_inbound_at = (
        ticket.messages.filter(
            visibility=TicketMessage.Visibility.PUBLIC,
            direction=TicketMessage.Direction.INBOUND,
        )
        .order_by("-created_at")
        .values_list("created_at", flat=True)
        .first()
    )
    if latest_inbound_at:
        TicketReadState.objects.update_or_create(
            user=user,
            ticket=ticket,
            defaults={"last_read_at": latest_inbound_at},
        )
    ticket.unread_message_count = 0


@require_http_methods(["GET"])
def request_form_lookups(request):
    issue_types = IssueType.objects.filter(active=True).prefetch_related(
        "details", "device_options"
    )
    return JsonResponse(
        {
            "buildings": [
                {"id": building.id, "name": building.name}
                for building in Building.objects.filter(active=True)
            ],
            "issue_types": [
                {
                    "id": issue_type.id,
                    "name": issue_type.name,
                    "requires_device": issue_type.requires_device,
                    "details": [
                        {"id": detail.id, "name": detail.name}
                        for detail in issue_type.details.all()
                        if detail.active
                    ],
                    "device_options": [
                        {"id": device.id, "name": device.name}
                        for device in issue_type.device_options.all()
                        if device.active
                    ],
                }
                for issue_type in issue_types
            ]
        }
    )


@require_http_methods(["GET"])
def technician_collection(request):
    if not is_technician_request(request):
        return JsonResponse({"error": "technician_required"}, status=403)
    technicians = (
        User.objects.filter(is_active=True)
        .exclude(email="")
        .filter(Q(is_superuser=True) | Q(groups__name__in=HELPDESK_STAFF_GROUPS))
        .distinct()
        .order_by("first_name", "last_name", "email", "username")
    )
    return JsonResponse(
        {
            "technicians": [
                {
                    "id": technician.id,
                    "name": display_name(technician),
                    "email": technician.email,
                }
                for technician in technicians
            ],
        }
    )


@require_http_methods(["GET"])
def requester_directory(request):
    if (
        request.headers.get("X-Portal-Mode") != "staff"
        or not can_submit_on_behalf(request.user)
    ):
        return JsonResponse({"error": "submit_for_permission_required"}, status=403)

    requesters = list(
        User.objects.filter(is_active=True, groups__name=HELPDESK_REQUESTER_GROUP)
        .exclude(email="")
        .exclude(pk=request.user.pk)
        .order_by("first_name", "last_name", "email", "username")
    )
    requesters = [requester for requester in requesters if is_staff_email(requester.email)]
    profiles = {
        profile.user_id: profile
        for profile in RequesterProfile.objects.filter(
            user_id__in=[requester.id for requester in requesters]
        )
    }

    return JsonResponse(
        {
            "requesters": [
                {
                    "id": requester.id,
                    "name": display_name(requester),
                    "email": requester.email,
                    "building": profiles[requester.id].default_building
                    if requester.id in profiles
                    else "",
                    "location": profiles[requester.id].default_location
                    if requester.id in profiles
                    else "",
                }
                for requester in requesters
            ]
        }
    )


def _report_query(request):
    queryset = Ticket.objects.all()
    filters = {
        "start": request.GET.get("start", "").strip(),
        "end": request.GET.get("end", "").strip(),
        "building": request.GET.get("building", "").strip(),
        "category": request.GET.get("category", "").strip(),
        "technician": request.GET.get("technician", "").strip().lower(),
    }
    try:
        if filters["start"]:
            queryset = queryset.filter(created_at__date__gte=date.fromisoformat(filters["start"]))
        if filters["end"]:
            queryset = queryset.filter(created_at__date__lte=date.fromisoformat(filters["end"]))
    except ValueError:
        return None, filters, "invalid_report_date"
    if filters["building"]:
        queryset = queryset.filter(building=filters["building"])
    if filters["category"]:
        queryset = queryset.filter(category=filters["category"])
    if filters["technician"]:
        if filters["technician"] == "unassigned":
            queryset = queryset.filter(assignee_email="")
        else:
            queryset = queryset.filter(assignee_email__iexact=filters["technician"])
    return queryset, filters, None


def _report_breakdown(queryset, field, labels=None, empty_label="Not set"):
    rows = queryset.values(field).annotate(count=Count("id")).order_by("-count", field)
    return [
        {
            "label": (labels or {}).get(row[field], row[field]) or empty_label,
            "count": row["count"],
        }
        for row in rows
    ]


def _report_payload(queryset, filters):
    closed_statuses = [Ticket.Status.RESOLVED, Ticket.Status.CLOSED]
    technicians = (
        User.objects.filter(is_active=True)
        .exclude(email="")
        .filter(Q(is_superuser=True) | Q(groups__name__in=HELPDESK_STAFF_GROUPS))
        .distinct()
        .order_by("first_name", "last_name", "email")
    )
    daily = (
        queryset.annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(count=Count("id"))
        .order_by("day")
    )
    return {
        "filters": filters,
        "filter_options": {
            "buildings": list(
                Building.objects.filter(active=True).values_list("name", flat=True)
            ),
            "categories": list(
                IssueType.objects.filter(active=True).values_list("name", flat=True)
            ),
            "technicians": [
                {"name": display_name(technician), "email": technician.email}
                for technician in technicians
            ],
        },
        "metrics": {
            "total": queryset.count(),
            "open": queryset.exclude(status__in=closed_statuses).count(),
            "resolved": queryset.filter(status__in=closed_statuses).count(),
            "unassigned": queryset.filter(assignee_email="").count(),
            "needs_attention": queryset.filter(
                status__in=[Ticket.Status.NEW, Ticket.Status.NEEDS_ATTENTION]
            ).count(),
        },
        "breakdowns": {
            "status": _report_breakdown(
                queryset, "status", labels=dict(Ticket.Status.choices)
            ),
            "category": _report_breakdown(queryset, "category"),
            "building": _report_breakdown(queryset, "building"),
            "priority": _report_breakdown(queryset, "priority"),
            "technician": _report_breakdown(
                queryset, "assignee_name", empty_label="Unassigned"
            ),
            "channel": _report_breakdown(
                queryset, "channel", labels=dict(Ticket.Channel.choices)
            ),
        },
        "daily": [
            {"date": row["day"].isoformat(), "count": row["count"]}
            for row in daily
        ],
    }


@require_http_methods(["GET"])
def report_summary(request):
    if (
        request.headers.get("X-Portal-Mode") != "tech"
        or not can_view_helpdesk_reports(request.user)
    ):
        return JsonResponse({"error": "report_access_denied"}, status=403)
    queryset, filters, error = _report_query(request)
    if error:
        return JsonResponse({"error": error}, status=400)
    return JsonResponse(_report_payload(queryset, filters))


@require_http_methods(["GET"])
def report_export(request):
    if (
        request.headers.get("X-Portal-Mode") != "tech"
        or not can_view_helpdesk_reports(request.user)
    ):
        return JsonResponse({"error": "report_access_denied"}, status=403)
    queryset, filters, error = _report_query(request)
    if error:
        return JsonResponse({"error": error}, status=400)
    payload = _report_payload(queryset, filters)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="wcsd-helpdesk-report.csv"'
    writer = csv.writer(response)
    writer.writerow(["WCSD Help Desk Report"])
    writer.writerow(["Start", filters["start"] or "All time"])
    writer.writerow(["End", filters["end"] or "All time"])
    writer.writerow(["Building", filters["building"] or "All"])
    writer.writerow(["Issue type", filters["category"] or "All"])
    writer.writerow(["Technician", filters["technician"] or "All"])
    writer.writerow([])
    writer.writerow(["Metric", "Tickets"])
    for label, value in payload["metrics"].items():
        writer.writerow([label.replace("_", " ").title(), value])
    for breakdown_name, items in payload["breakdowns"].items():
        writer.writerow([])
        writer.writerow([breakdown_name.replace("_", " ").title(), "Tickets"])
        for item in items:
            writer.writerow([item["label"], item["count"]])
    writer.writerow([])
    writer.writerow(["Created date", "Tickets"])
    for item in payload["daily"]:
        writer.writerow([item["date"], item["count"]])
    return response


@require_http_methods(["GET"])
def healthz(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return JsonResponse({"status": "unhealthy", "database": "unavailable"}, status=503)
    return JsonResponse({"status": "ok", "database": "ok"})


@require_http_methods(["GET"])
def api_config(request):
    mail = mail_configuration_summary()
    return JsonResponse(
        {
            "auth_mode": "local_accounts",
            "guest_tickets": True,
            "self_service_accounts": True,
            "self_service_email_domain": settings.SELF_SERVICE_EMAIL_DOMAIN,
            "email_verification_enabled": True,
            "technician_accounts": "admin_created",
            "mail_mode": mail["mode"],
            "from_email": mail["from_email"],
            "mail": mail,
            "session_days": round(settings.SESSION_COOKIE_AGE / 86400),
            "backend_persistence": True,
        }
    )


@ensure_csrf_cookie
@require_http_methods(["GET"])
def auth_session(request):
    return JsonResponse(serialize_user(request.user))


@require_http_methods(["POST"])
def auth_register(request):
    if request.user.is_authenticated:
        return JsonResponse({"error": "already_authenticated"}, status=400)
    try:
        data = read_json(request)
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)

    name = str(data.get("name", "")).strip()
    email = normalized_email(data.get("email"))
    password = str(data.get("password", ""))
    if not name or not email or not password:
        return JsonResponse({"error": "name_email_password_required"}, status=400)
    try:
        validate_email(email)
    except ValidationError:
        return JsonResponse({"error": "invalid_email"}, status=400)
    required_domain = settings.SELF_SERVICE_EMAIL_DOMAIN
    if not is_staff_email(email):
        return JsonResponse(
            {"error": "account_domain_required", "domain": required_domain}, status=400
        )
    if User.objects.filter(Q(username__iexact=email) | Q(email__iexact=email)).exists():
        return JsonResponse({"error": "account_exists"}, status=409)
    complexity_errors = self_service_password_errors(password)
    if complexity_errors:
        return JsonResponse(
            {"error": "weak_password", "messages": complexity_errors}, status=400
        )
    provisional_user = User(username=email, email=email, first_name=name)
    try:
        validate_password(password, provisional_user)
    except ValidationError as error:
        return JsonResponse({"error": "weak_password", "messages": error.messages}, status=400)

    now = timezone.now()
    challenge = EmailVerificationChallenge.objects.filter(email=email).first()
    if challenge and challenge.updated_at > now - timedelta(seconds=60):
        return JsonResponse(
            {"error": "verification_code_recently_sent", "retry_after": 60},
            status=429,
        )
    if challenge and challenge.window_started_at > now - timedelta(hours=1):
        if challenge.send_count >= 5:
            return JsonResponse(
                {"error": "verification_rate_limited", "retry_after": 3600},
                status=429,
            )
        send_count = challenge.send_count + 1
        window_started_at = challenge.window_started_at
    else:
        send_count = 1
        window_started_at = now

    code = f"{secrets.randbelow(1_000_000):06d}"
    challenge, _ = EmailVerificationChallenge.objects.update_or_create(
        email=email,
        defaults={
            "name": name,
            "password_hash": make_password(password),
            "code_hash": make_password(code),
            "expires_at": now + timedelta(minutes=10),
            "attempts": 0,
            "send_count": send_count,
            "window_started_at": window_started_at,
        },
    )
    delivery = send_account_verification_code(email, name, code)
    if not delivery["sent"]:
        challenge.delete()
        return JsonResponse(
            {
                "error": "verification_email_failed",
                "reason": delivery.get("reason"),
            },
            status=503,
        )
    return JsonResponse(
        {
            "verification_required": True,
            "challenge_id": str(challenge.id),
            "email": email,
            "expires_in": 600,
        },
        status=202,
    )


@require_http_methods(["POST"])
def auth_register_verify(request):
    if request.user.is_authenticated:
        return JsonResponse({"error": "already_authenticated"}, status=400)
    try:
        data = read_json(request)
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)
    challenge_id = str(data.get("challenge_id", "")).strip()
    code = str(data.get("code", "")).strip()
    if not challenge_id or not code:
        return JsonResponse({"error": "verification_code_required"}, status=400)

    with transaction.atomic():
        challenge = (
            EmailVerificationChallenge.objects.select_for_update()
            .filter(pk=challenge_id)
            .first()
        )
        if challenge is None:
            return JsonResponse({"error": "verification_invalid"}, status=400)
        if challenge.expires_at <= timezone.now():
            return JsonResponse({"error": "verification_expired"}, status=400)
        if challenge.attempts >= 5:
            return JsonResponse({"error": "verification_locked"}, status=429)
        if not check_password(code, challenge.code_hash):
            challenge.attempts += 1
            challenge.save(update_fields=["attempts", "updated_at"])
            return JsonResponse(
                {
                    "error": "verification_invalid",
                    "attempts_remaining": max(0, 5 - challenge.attempts),
                },
                status=400,
            )
        if User.objects.filter(
            Q(username__iexact=challenge.email) | Q(email__iexact=challenge.email)
        ).exists():
            return JsonResponse({"error": "account_exists"}, status=409)

        user = User(
            username=challenge.email,
            email=challenge.email,
            first_name=challenge.name,
            password=challenge.password_hash,
            is_staff=False,
            is_superuser=False,
        )
        user.save()
        user.groups.add(Group.objects.get(name=HELPDESK_REQUESTER_GROUP))
        challenge.delete()

    login(request, user)
    request.session.set_expiry(settings.SESSION_COOKIE_AGE)
    return JsonResponse(serialize_user(user), status=201)


@require_http_methods(["POST"])
def auth_login(request):
    try:
        data = read_json(request)
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)
    identifier = normalized_email(
        data.get("login") or data.get("email") or data.get("username")
    )
    password = str(data.get("password", ""))
    if not identifier or not password:
        return JsonResponse({"error": "credentials_required"}, status=400)

    matching_user = User.objects.filter(email__iexact=identifier).first()
    username = matching_user.get_username() if matching_user else identifier
    user = authenticate(request, username=username, password=password)
    if user is None or not user.is_active:
        return JsonResponse({"error": "invalid_credentials"}, status=401)
    login(request, user)
    remember = data.get("remember", True) is not False
    request.session.set_expiry(settings.SESSION_COOKIE_AGE if remember else 0)
    return JsonResponse(serialize_user(user))


@require_http_methods(["POST"])
def auth_logout(request):
    logout(request)
    return JsonResponse({"ok": True})


@require_http_methods(["GET", "POST"])
def alert_collection(request):
    technician = is_technician_request(request)
    if request.method == "GET":
        alerts = ServiceAlert.objects.select_related("created_by")
        if not technician:
            now = timezone.now()
            alerts = alerts.filter(active=True, starts_at__lte=now).filter(
                Q(ends_at__isnull=True) | Q(ends_at__gt=now)
            )
        return JsonResponse(
            {
                "alerts": [
                    serialize_alert(alert, include_admin=technician)
                    for alert in alerts[:50]
                ],
                "mail": mail_configuration_summary() if technician else None,
            }
        )

    if not technician:
        return JsonResponse({"error": "technician_required"}, status=403)
    try:
        data = read_json(request)
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)

    title = str(data.get("title", "")).strip()
    message = str(data.get("message", "")).strip()
    severity = str(data.get("severity", ServiceAlert.Severity.WARNING))
    if not title or not message:
        return JsonResponse({"error": "alert_title_message_required"}, status=400)
    if severity not in dict(ServiceAlert.Severity.choices):
        return JsonResponse({"error": "invalid_alert_severity"}, status=400)

    email_requested = bool(data.get("send_email"))
    email_audience = str(data.get("email_audience", ServiceAlert.EmailAudience.NONE))
    if email_audience not in dict(ServiceAlert.EmailAudience.choices):
        return JsonResponse({"error": "invalid_email_audience"}, status=400)
    if not email_requested:
        email_audience = ServiceAlert.EmailAudience.NONE

    ends_at = None
    if data.get("ends_at"):
        ends_at = parse_datetime(str(data["ends_at"]))
        if ends_at is None:
            return JsonResponse({"error": "invalid_alert_end_time"}, status=400)
        if timezone.is_naive(ends_at):
            ends_at = timezone.make_aware(ends_at)

    alert = ServiceAlert.objects.create(
        title=title,
        message=message,
        severity=severity,
        active=True,
        starts_at=timezone.now(),
        ends_at=ends_at,
        email_audience=email_audience,
        created_by=request.user,
    )
    email_result = None
    if email_requested:
        email_result = send_service_alert(alert)
        alert.refresh_from_db()
    return JsonResponse(
        {
            "alert": serialize_alert(alert, include_admin=True),
            "email_result": email_result,
        },
        status=201,
    )


@require_http_methods(["PATCH"])
def alert_detail(request, alert_id):
    if not is_technician_request(request):
        return JsonResponse({"error": "technician_required"}, status=403)
    try:
        alert = ServiceAlert.objects.select_related("created_by").get(pk=alert_id)
    except ServiceAlert.DoesNotExist as error:
        raise Http404 from error
    try:
        data = read_json(request)
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)
    if "active" in data:
        alert.active = bool(data["active"])
    alert.save(update_fields=["active", "updated_at"])
    return JsonResponse(serialize_alert(alert, include_admin=True))


@require_http_methods(["GET", "POST"])
def ticket_collection(request):
    if request.method == "GET":
        if not request.user.is_authenticated:
            return JsonResponse({"error": "authentication_required"}, status=401)
        if is_technician_request(request):
            tickets = list(
                Ticket.objects.select_related("submitted_by_user")
                .prefetch_related("messages", "attachments")
                .all()[:200]
            )
            annotate_unread_message_counts(tickets, request.user)
        else:
            tickets = list(
                Ticket.objects.select_related("submitted_by_user")
                .prefetch_related("messages", "attachments")
                .filter(
                    Q(requester_user=request.user) | Q(submitted_by_user=request.user)
                )
                .all()[:200]
            )
        return JsonResponse(
            {
                "tickets": [
                    serialize_ticket(
                        ticket,
                        include_messages=False,
                        include_internal=is_technician_request(request),
                    )
                    for ticket in tickets
                ]
            }
        )

    portal_mode = request.headers.get(
        "X-Portal-Mode", "staff" if request.user.is_authenticated else "guest"
    )
    if portal_mode == "staff" and not request.user.is_authenticated:
        return JsonResponse({"error": "authentication_required"}, status=401)
    if portal_mode == "tech" and not is_technician_request(request):
        return JsonResponse({"error": "technician_required"}, status=403)

    try:
        data = read_json(request)
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)
    required = ["title", "category", "building", "location"]
    missing = [field for field in required if not str(data.get(field, "")).strip()]
    if missing:
        return JsonResponse({"error": "missing_fields", "fields": missing}, status=400)

    category = str(data["category"]).strip()
    issue_detail = str(data.get("symptom") or data["title"]).strip()
    issue_type = IssueType.objects.filter(active=True, name=category).first()
    if issue_type is None:
        return JsonResponse({"error": "invalid_issue_type"}, status=400)
    if not issue_type.details.filter(active=True, name=issue_detail).exists():
        return JsonResponse({"error": "invalid_issue_detail"}, status=400)
    building = str(data["building"]).strip()
    if not Building.objects.filter(active=True, name=building).exists():
        return JsonResponse({"error": "invalid_building"}, status=400)

    requester = data.get("requester") or {}
    submit_for = data.get("submit_for") or {}
    authenticated_requester = request.user.is_authenticated and portal_mode != "guest"
    guest_token = ""
    requester_user = None
    submitted_by_user = None
    if authenticated_requester and submit_for:
        if not can_submit_on_behalf(request.user):
            return JsonResponse({"error": "submit_for_permission_required"}, status=403)
        if portal_mode == "staff":
            try:
                requester_user_id = int(submit_for.get("user_id"))
            except (TypeError, ValueError):
                requester_user_id = None
            requester_user = (
                User.objects.filter(pk=requester_user_id, is_active=True)
                .filter(groups__name=HELPDESK_REQUESTER_GROUP)
                .exclude(pk=request.user.pk)
                .exclude(email="")
                .first()
            )
            if requester_user is None or not is_staff_email(requester_user.email):
                return JsonResponse({"error": "submit_for_account_required"}, status=400)
            requester_name = display_name(requester_user)
            requester_email = requester_user.email
        else:
            requester_name = str(submit_for.get("name", "")).strip()
            requester_email = normalized_email(submit_for.get("email"))
            if not requester_name or not requester_email:
                return JsonResponse({"error": "submit_for_name_email_required"}, status=400)
            try:
                validate_email(requester_email)
            except ValidationError:
                return JsonResponse({"error": "invalid_email"}, status=400)
            if not is_staff_email(requester_email):
                return JsonResponse(
                    {
                        "error": "submit_for_staff_domain_required",
                        "domain": settings.SELF_SERVICE_EMAIL_DOMAIN,
                    },
                    status=400,
                )
            requester_user = User.objects.filter(email__iexact=requester_email).first()
        submitted_by_user = request.user
        if requester_user is None:
            guest_token = secrets.token_urlsafe(24)
    elif authenticated_requester:
        requester_user = request.user
        requester_name = display_name(request.user)
        requester_email = request.user.email
    else:
        requester_name = str(requester.get("name", "")).strip()
        requester_email = normalized_email(requester.get("email"))
        if not requester_name or not requester_email:
            return JsonResponse({"error": "guest_name_email_required"}, status=400)
        try:
            validate_email(requester_email)
        except ValidationError:
            return JsonResponse({"error": "invalid_email"}, status=400)
        source_hash = request_ip_hash(request)
        cutoff = timezone.now() - timedelta(hours=1)
        if (
            Ticket.objects.filter(
                requester_user__isnull=True,
                source_ip_hash=source_hash,
                created_at__gte=cutoff,
            ).count()
            >= 5
            or Ticket.objects.filter(
                requester_user__isnull=True,
                requester_email__iexact=requester_email,
                created_at__gte=cutoff,
            ).count()
            >= 5
        ):
            return JsonResponse(
                {"error": "guest_rate_limited", "retry_after": 3600}, status=429
            )
        guest_token = secrets.token_urlsafe(24)

    impact = str(data.get("impact", "Individual"))
    ticket = Ticket.objects.create(
        title=str(data["title"]).strip(),
        requester_name=requester_name,
        requester_email=requester_email,
        requester_user=requester_user,
        submitted_by_user=submitted_by_user,
        source_ip_hash=request_ip_hash(request) if not authenticated_requester else "",
        category=category,
        symptom=issue_detail,
        details=str(data.get("details", "")).strip(),
        building=building,
        location=str(data["location"]).strip(),
        impact=impact,
        priority=priority_for_impact(impact),
        device_type=str(data.get("device_type", "")).strip(),
        asset_tag=str(data.get("asset_tag", "")).strip(),
        channel=(
            Ticket.Channel.TECHNICIAN
            if is_technician_request(request)
            else data.get("channel", Ticket.Channel.PORTAL)
        ),
    )
    if guest_token:
        ticket.set_guest_access_token(guest_token)
        ticket.save(
            update_fields=[
                "guest_access_token_hash",
                "encrypted_guest_access_token",
                "updated_at",
            ]
        )
    if requester_user and not submitted_by_user:
        RequesterProfile.objects.update_or_create(
            user=requester_user,
            defaults={
                "default_building": ticket.building,
                "default_location": ticket.location,
            },
        )
    initial_author = display_name(request.user) if submitted_by_user else requester_name
    initial_body = ticket.details or f"Requester selected: {ticket.symptom or ticket.title}."
    if submitted_by_user:
        initial_body = f"Submitted on behalf of {requester_name}.\n\n{initial_body}"
    TicketMessage.objects.create(
        ticket=ticket,
        author_name=initial_author,
        author_email=request.user.email if submitted_by_user else requester_email,
        body=initial_body,
        visibility=TicketMessage.Visibility.PUBLIC,
        direction=TicketMessage.Direction.INBOUND,
    )
    response = serialize_ticket(ticket, include_messages=True)
    response["email_result"] = send_ticket_confirmation(ticket, guest_token)
    response["technician_alert_result"] = send_new_ticket_notification(ticket)
    if guest_token:
        response["guest_token"] = guest_token
    return JsonResponse(response, status=201)


def get_ticket(ticket_id):
    try:
        return (
            Ticket.objects.select_related("submitted_by_user")
            .prefetch_related("messages", "attachments")
            .get(pk=ticket_id)
        )
    except Ticket.DoesNotExist as error:
        raise Http404 from error


@require_http_methods(["GET", "PATCH"])
def ticket_detail(request, ticket_id):
    ticket = get_ticket(ticket_id)
    access = ticket_access(ticket, request)
    if access is None:
        return JsonResponse({"error": "ticket_access_denied"}, status=403)
    if request.method == "GET":
        if access == "technician":
            mark_ticket_messages_read(ticket, request.user)
        return JsonResponse(
            serialize_ticket(
                ticket,
                include_messages=True,
                include_internal=access == "technician",
            )
        )
    if access != "technician":
        return JsonResponse({"error": "technician_required"}, status=403)

    try:
        data = read_json(request)
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)
    if "status" in data and data["status"] not in dict(Ticket.Status.choices):
        return JsonResponse({"error": "invalid_status"}, status=400)
    if "assignee_email" in data:
        assignee_email = normalized_email(data.get("assignee_email"))
        if assignee_email:
            assignee_user = (
                User.objects.filter(is_active=True, email__iexact=assignee_email)
                .filter(Q(is_staff=True) | Q(is_superuser=True))
                .first()
            )
            if assignee_user is None:
                return JsonResponse({"error": "invalid_assignee"}, status=400)
            data["assignee_name"] = display_name(assignee_user)
            data["assignee_email"] = assignee_user.email
        else:
            data["assignee_name"] = ""
            data["assignee_email"] = ""
    original_status = ticket.status
    original_assignee_name = ticket.assignee_name
    original_assignee_email = ticket.assignee_email
    editable = {
        "status",
        "priority",
        "category",
        "impact",
        "assignee_name",
        "assignee_email",
        "building",
        "location",
        "device_type",
        "asset_tag",
    }
    update_fields = []
    for field in editable:
        if field in data:
            setattr(ticket, field, data[field])
            update_fields.append(field)
    if "assignee_name" in data and "assignee_email" not in data:
        if ticket.assignee_name == display_name(request.user):
            ticket.assignee_email = request.user.email
        elif not ticket.assignee_name:
            ticket.assignee_email = ""
        if "assignee_email" not in update_fields:
            update_fields.append("assignee_email")
    notification_result = None
    technician_notification_result = None
    if update_fields:
        update_fields.append("updated_at")
        ticket.save(update_fields=update_fields)
        changes = []
        if original_status != ticket.status:
            changes.append(f"Ticket status changed to {ticket.get_status_display()}.")
        if original_assignee_name != ticket.assignee_name:
            changes.append(
                f"{ticket.assignee_name} is now assigned to this ticket."
                if ticket.assignee_name
                else "This ticket is currently unassigned."
            )
        if changes:
            notification = TicketMessage.objects.create(
                ticket=ticket,
                author_name=display_name(request.user),
                author_email=request.user.email,
                body=" ".join(changes),
                visibility=TicketMessage.Visibility.PUBLIC,
                direction=TicketMessage.Direction.OUTBOUND,
                delivery_status=(
                    TicketMessage.DeliveryStatus.PENDING
                    if mail_is_configured()
                    else TicketMessage.DeliveryStatus.NOT_APPLICABLE
                ),
            )
            notification_result = send_ticket_status_update(notification)
        if (
            ticket.assignee_email
            and ticket.assignee_email.lower() != original_assignee_email.lower()
        ):
            technician_notification_result = send_assigned_technician_notification(
                ticket,
                "Ticket assigned",
                f"{display_name(request.user)} assigned this ticket to you.",
            )
    response = serialize_ticket(ticket, include_messages=True, include_internal=True)
    if notification_result is not None:
        response["notification_result"] = notification_result
    if technician_notification_result is not None:
        response["technician_notification_result"] = technician_notification_result
    return JsonResponse(response)


@require_http_methods(["GET", "POST"])
def ticket_messages(request, ticket_id):
    ticket = get_ticket(ticket_id)
    access = ticket_access(ticket, request)
    if access is None:
        return JsonResponse({"error": "ticket_access_denied"}, status=403)
    if request.method == "GET":
        messages = ticket.messages.all()
        if access != "technician":
            messages = messages.exclude(visibility=TicketMessage.Visibility.INTERNAL)
        return JsonResponse({"messages": [serialize_message(message) for message in messages]})

    try:
        data = read_json(request)
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)
    body = str(data.get("body", "")).strip()
    if not body:
        return JsonResponse({"error": "message_body_required"}, status=400)

    if access == "technician":
        visibility = data.get("visibility", TicketMessage.Visibility.PUBLIC)
        if visibility not in dict(TicketMessage.Visibility.choices):
            return JsonResponse({"error": "invalid_visibility"}, status=400)
        outbound = visibility == TicketMessage.Visibility.PUBLIC
        author_name = display_name(request.user)
        author_email = request.user.email
        direction = (
            TicketMessage.Direction.OUTBOUND
            if outbound
            else TicketMessage.Direction.SYSTEM
        )
        delivery_status = (
            TicketMessage.DeliveryStatus.PENDING
            if outbound and mail_is_configured()
            else TicketMessage.DeliveryStatus.NOT_APPLICABLE
        )
        first_technician_reply = outbound and not ticket.messages.filter(
            visibility=TicketMessage.Visibility.PUBLIC,
            direction=TicketMessage.Direction.OUTBOUND,
        ).exists()
    else:
        visibility = TicketMessage.Visibility.PUBLIC
        author_name = ticket.requester_name
        author_email = ticket.requester_email
        direction = TicketMessage.Direction.INBOUND
        delivery_status = TicketMessage.DeliveryStatus.NOT_APPLICABLE
        first_technician_reply = False

    message = TicketMessage.objects.create(
        ticket=ticket,
        author_name=author_name,
        author_email=author_email,
        body=body,
        visibility=visibility,
        direction=direction,
        delivery_status=delivery_status,
    )
    email_result = None
    technician_notification_result = None
    if access == "technician" and visibility == TicketMessage.Visibility.PUBLIC:
        update_fields = ["updated_at"]
        if first_technician_reply and not ticket.assignee_email:
            ticket.assignee_name = author_name
            ticket.assignee_email = author_email
            update_fields.extend(["assignee_name", "assignee_email"])
        if ticket.status != Ticket.Status.IN_PROGRESS:
            ticket.status = Ticket.Status.IN_PROGRESS
            update_fields.append("status")
        ticket.save(update_fields=update_fields)
        email_result = send_ticket_reply(message)
        message.refresh_from_db()
    if access != "technician":
        ticket.status = Ticket.Status.NEEDS_ATTENTION
        ticket.save(update_fields=["status", "updated_at"])
        technician_notification_result = send_assigned_technician_notification(
            ticket,
            "New message",
            f"{ticket.requester_name} wrote:\n\n{message.body}",
        )
    elif not (access == "technician" and visibility == TicketMessage.Visibility.PUBLIC):
        ticket.save(update_fields=["updated_at"])
    response = serialize_message(message)
    response["ticket"] = serialize_ticket(ticket, include_messages=False)
    if email_result is not None:
        response["email_result"] = email_result
    if technician_notification_result is not None:
        response["technician_notification_result"] = technician_notification_result
    return JsonResponse(response, status=201)


@require_http_methods(["GET", "POST"])
def ticket_attachments(request, ticket_id):
    ticket = get_ticket(ticket_id)
    access = ticket_access(ticket, request)
    if access is None:
        return JsonResponse({"error": "ticket_access_denied"}, status=403)
    if request.method == "GET":
        return JsonResponse(
            {
                "attachments": [
                    serialize_attachment(attachment)
                    for attachment in ticket.attachments.all()
                ]
            }
        )

    uploads = request.FILES.getlist("files")
    if not uploads:
        return JsonResponse({"error": "attachment_required"}, status=400)
    if len(uploads) > MAX_ATTACHMENTS_PER_REQUEST:
        return JsonResponse(
            {"error": "too_many_attachments", "maximum": MAX_ATTACHMENTS_PER_REQUEST},
            status=400,
        )
    if access == "technician":
        uploaded_by_name = display_name(request.user)
        uploaded_by_email = request.user.email
    elif request.user.is_authenticated:
        uploaded_by_name = display_name(request.user)
        uploaded_by_email = request.user.email
    else:
        uploaded_by_name = ticket.requester_name
        uploaded_by_email = ticket.requester_email

    try:
        for uploaded_file in uploads:
            validate_attachment(uploaded_file.name, uploaded_file.size)
    except ValueError as error:
        return JsonResponse({"error": str(error)}, status=400)

    saved = []
    for uploaded_file in uploads:
        try:
            attachment = save_uploaded_attachment(
                ticket=ticket,
                uploaded_file=uploaded_file,
                uploaded_by_name=uploaded_by_name,
                uploaded_by_email=uploaded_by_email,
            )
        except ValueError as error:
            return JsonResponse({"error": str(error)}, status=400)
        saved.append(attachment)
    ticket.save(update_fields=["updated_at"])
    technician_notification_result = None
    if access != "technician":
        technician_notification_result = send_assigned_technician_notification(
            ticket,
            "Requester added an attachment",
            f"{uploaded_by_name} uploaded {len(saved)} new attachment(s).",
        )
    response = {"attachments": [serialize_attachment(attachment) for attachment in saved]}
    if technician_notification_result is not None:
        response["technician_notification_result"] = technician_notification_result
    return JsonResponse(response, status=201)


@require_http_methods(["GET"])
def attachment_download(request, attachment_id):
    try:
        attachment = TicketAttachment.objects.select_related(
            "ticket", "ticket__submitted_by_user"
        ).get(pk=attachment_id)
    except TicketAttachment.DoesNotExist as error:
        raise Http404 from error
    if ticket_access(attachment.ticket, request) is None:
        return JsonResponse({"error": "ticket_access_denied"}, status=403)
    attachment.file.open("rb")
    response = FileResponse(
        attachment.file,
        as_attachment=True,
        filename=attachment.original_name,
        content_type=attachment.content_type or "application/octet-stream",
    )
    response["X-Content-Type-Options"] = "nosniff"
    return response
