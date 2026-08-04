import json
from email.message import EmailMessage as StandardEmailMessage
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .mailing import (
    mail_configuration_summary,
    send_configuration_test,
    send_new_ticket_notification,
)
from .inbound_mail import import_inbound_reply, poll_inbound_mail
from .models import (
    Building,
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
    HELPDESK_TECHNICIAN_GROUP,
    ensure_helpdesk_security_groups,
)


User = get_user_model()


class HelpdeskApiTests(TestCase):
    def post_json(self, name, payload):
        return self.client.post(
            reverse(name),
            data=json.dumps(payload),
            content_type="application/json",
        )

    def tech_post_json(self, name, payload, args=None):
        return self.client.post(
            reverse(name, args=args or []),
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_X_PORTAL_MODE="tech",
        )

    def tech_patch_json(self, name, payload, args=None):
        return self.client.patch(
            reverse(name, args=args or []),
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_X_PORTAL_MODE="tech",
        )

    def create_technician(self, email="tech@wcsd.org", **extra_fields):
        technician = User.objects.create_user(
            username=email,
            email=email,
            password="Technician-482!",
            is_staff=True,
            **extra_fields,
        )
        technician.groups.add(Group.objects.get(name=HELPDESK_TECHNICIAN_GROUP))
        return technician

    def register_and_verify(self, name, email, password):
        mail_settings = override_settings(
            TICKET_MAIL_MODE="gmail_smtp",
            EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
            EMAIL_HOST_USER="helpdesk@wcsd.org",
            EMAIL_HOST_PASSWORD="test-app-password",
            HELPDESK_FROM_EMAIL="helpdesk@wcsd.org",
            HELPDESK_REPLY_TO_EMAIL="helpdesk@wcsd.org",
        )
        with mail_settings, patch("tickets.views.secrets.randbelow", return_value=123456):
            started = self.post_json(
                "auth-register",
                {"name": name, "email": email, "password": password},
            )
            self.assertEqual(started.status_code, 202)
            self.assertEqual(mail.outbox[-1].to, [email])
            verified = self.post_json(
                "auth-register-verify",
                {
                    "challenge_id": started.json()["challenge_id"],
                    "code": "123456",
                },
            )
        self.assertEqual(verified.status_code, 201)
        return verified

    def test_health_check_includes_database(self):
        response = self.client.get("/healthz")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "database": "ok"})

    def test_request_form_lookups_are_admin_managed(self):
        Building.objects.create(name="Maintenance Shop", sort_order=5)
        custom_type = IssueType.objects.create(
            name="Facilities Technology",
            requires_device=True,
            sort_order=5,
        )
        custom_type.details.create(name="Door access reader", sort_order=10)
        custom_type.device_options.create(name="Main entrance reader", sort_order=10)

        response = self.client.get(reverse("request-form-lookups"))

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["buildings"][0]["name"], "Maintenance Shop")
        custom = payload["issue_types"][0]
        self.assertEqual(custom["name"], "Facilities Technology")
        self.assertTrue(custom["requires_device"])
        self.assertEqual(custom["details"][0]["name"], "Door access reader")
        self.assertEqual(custom["device_options"][0]["name"], "Main entrance reader")

    def test_self_registration_enforces_requested_password_rules(self):
        invalid_passwords = {
            "short": "Short1!",
            "uppercase": "lowercase8!",
            "number": "NoNumber!",
            "special": "NoSpecial8",
        }
        for index, (missing_rule, password) in enumerate(invalid_passwords.items()):
            with self.subTest(missing_rule=missing_rule):
                response = self.post_json(
                    "auth-register",
                    {
                        "name": "Test Requester",
                        "email": f"password-test-{index}@wcsd.org",
                        "password": password,
                    },
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["error"], "weak_password")

        accepted = self.register_and_verify(
            "Valid Requester",
            "valid-password@wcsd.org",
            "Northstar8!",
        )
        self.assertEqual(accepted.status_code, 201)

    def test_guest_ticket_returns_one_time_access_token(self):
        response = self.post_json(
            "ticket-collection",
            {
                "title": "Projector shows no signal",
                "category": "Classroom Technology",
                "symptom": "Projector shows no signal",
                "building": "High School",
                "location": "Room 214",
                "impact": "Classroom",
                "requester": {
                    "name": "Jamie Reed",
                    "email": "jreed@wcsd.org",
                },
            },
        )

        self.assertEqual(response.status_code, 201)
        payload = response.json()
        self.assertTrue(payload["guest_token"])
        ticket = Ticket.objects.get()
        self.assertEqual(ticket.priority, Ticket.Priority.P2)
        self.assertEqual(ticket.messages.count(), 1)
        self.assertTrue(ticket.guest_access_token_hash)

        denied = self.client.get(reverse("ticket-detail", args=[ticket.id]))
        self.assertEqual(denied.status_code, 403)
        allowed = self.client.get(
            reverse("ticket-detail", args=[ticket.id]),
            HTTP_X_GUEST_TOKEN=payload["guest_token"],
        )
        self.assertEqual(allowed.status_code, 200)

    def test_requester_self_registration_and_own_ticket_list(self):
        response = self.register_and_verify(
            "Jamie Reed",
            "jreed@wcsd.org",
            "District-Helpdesk-482!",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["role"], "requester")
        self.assertTrue(
            User.objects.get(email="jreed@wcsd.org").groups.filter(
                name=HELPDESK_REQUESTER_GROUP
            ).exists()
        )

        created = self.post_json(
            "ticket-collection",
            {
                "title": "Application will not open",
                "category": "Software & Apps",
                "building": "High School",
                "location": "Room 214",
                "impact": "Individual",
            },
        )
        self.assertEqual(created.status_code, 201)
        self.assertNotIn("guest_token", created.json())
        profile = RequesterProfile.objects.get(user__email="jreed@wcsd.org")
        self.assertEqual(profile.default_building, "High School")
        self.assertEqual(profile.default_location, "Room 214")
        session = self.client.get(reverse("auth-session")).json()
        self.assertEqual(session["building"], "High School")
        self.assertEqual(session["location"], "Room 214")

        listed = self.client.get(reverse("ticket-collection"))
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.json()["tickets"]), 1)

    def test_self_registration_rejects_non_district_domain(self):
        response = self.post_json(
            "auth-register",
            {
                "name": "Outside User",
                "email": "outside@example.com",
                "password": "District-Helpdesk-482!",
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "account_domain_required")

        student = self.post_json(
            "auth-register",
            {
                "name": "Student User",
                "email": "student@stu.wcsd.org",
                "password": "District-Helpdesk-482!",
            },
        )
        self.assertEqual(student.status_code, 400)
        self.assertEqual(student.json()["error"], "account_domain_required")

    def test_requester_can_sign_back_in_with_login_field(self):
        User.objects.create_user(
            username="requester@wcsd.org",
            email="requester@wcsd.org",
            password="Requester-Login-482!",
        )

        response = self.post_json(
            "auth-login",
            {"login": "requester@wcsd.org", "password": "Requester-Login-482!"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["role"], "requester")
        self.assertGreaterEqual(self.client.session.get_expiry_age(), 2591900)

    def test_requester_can_choose_browser_session_only(self):
        User.objects.create_user(
            username="requester@wcsd.org",
            email="requester@wcsd.org",
            password="Requester-Login-482!",
        )

        response = self.post_json(
            "auth-login",
            {
                "login": "requester@wcsd.org",
                "password": "Requester-Login-482!",
                "remember": False,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_requester_cannot_use_technician_portal_header(self):
        requester = User.objects.create_user(
            username="requester@wcsd.org",
            email="requester@wcsd.org",
            password="Requester-Login-482!",
        )
        Ticket.objects.create(
            title="Another person's request",
            requester_name="Guest User",
            requester_email="guest@example.com",
            category="Other",
            building="District Office",
            location="Front Desk",
        )
        self.client.force_login(requester)

        response = self.client.get(
            reverse("ticket-collection"), HTTP_X_PORTAL_MODE="tech"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["tickets"], [])

    def test_technician_can_list_all_tickets(self):
        tech = self.create_technician()
        Ticket.objects.create(
            title="Guest request",
            requester_name="Guest User",
            requester_email="guest@example.com",
            category="Other",
            building="District Office",
            location="Front Desk",
        )
        self.client.force_login(tech)

        response = self.client.get(reverse("ticket-collection"), HTTP_X_PORTAL_MODE="tech")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["tickets"]), 1)

    def test_staff_portal_requires_an_account_to_submit(self):
        response = self.client.post(
            reverse("ticket-collection"),
            data=json.dumps({
                "title": "Projector shows no signal",
                "category": "Classroom Technology",
                "building": "High School",
                "location": "Room 214",
            }),
            content_type="application/json",
            HTTP_X_PORTAL_MODE="staff",
        )

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json()["error"], "authentication_required")

    def test_guest_submissions_are_rate_limited_by_source_and_email(self):
        payload = {
            "title": "Projector shows no signal",
            "category": "Classroom Technology",
            "symptom": "Projector shows no signal",
            "building": "High School",
            "location": "Room 214",
            "requester": {"name": "Guest Caller", "email": "guest@example.com"},
        }
        for _ in range(5):
            self.assertEqual(self.post_json("ticket-collection", payload).status_code, 201)

        limited = self.post_json("ticket-collection", payload)

        self.assertEqual(limited.status_code, 429)
        self.assertEqual(limited.json()["error"], "guest_rate_limited")

    def test_staff_member_can_submit_for_another_staff_member(self):
        submitter = User.objects.create_user(
            username="office@wcsd.org",
            email="office@wcsd.org",
            password="Main-Office-482!",
            first_name="Main Office",
        )
        requester = User.objects.create_user(
            username="teacher@wcsd.org",
            email="teacher@wcsd.org",
            password="Teacher-Login-482!",
            first_name="Teacher A",
        )
        requester.groups.add(Group.objects.get(name=HELPDESK_REQUESTER_GROUP))
        submitter.groups.add(Group.objects.get(name=HELPDESK_REQUEST_ON_BEHALF_GROUP))
        RequesterProfile.objects.create(
            user=requester,
            default_building="High School",
            default_location="Room 214",
        )
        self.client.force_login(submitter)
        created = self.client.post(
            reverse("ticket-collection"),
            data=json.dumps({
                "title": "Projector shows no signal",
                "category": "Classroom Technology",
                "symptom": "Projector shows no signal",
                "building": "High School",
                "location": "Room 214",
                "submit_for": {
                    "user_id": requester.id,
                    "name": "Ignored Name",
                    "email": "ignored@wcsd.org",
                },
            }),
            content_type="application/json",
            HTTP_X_PORTAL_MODE="staff",
        )

        self.assertEqual(created.status_code, 201)
        ticket = Ticket.objects.get()
        self.assertEqual(ticket.requester_user, requester)
        self.assertEqual(ticket.requester_name, "Teacher A")
        self.assertEqual(ticket.requester_email, "teacher@wcsd.org")
        self.assertEqual(ticket.submitted_by_user, submitter)
        self.assertEqual(len(self.client.get(reverse("ticket-collection")).json()["tickets"]), 1)
        self.client.force_login(requester)
        self.assertEqual(len(self.client.get(reverse("ticket-collection")).json()["tickets"]), 1)

    def test_request_on_behalf_directory_lists_active_staff_accounts_and_profiles(self):
        submitter = User.objects.create_user(
            username="office@wcsd.org",
            email="office@wcsd.org",
            password="Main-Office-482!",
        )
        teacher = User.objects.create_user(
            username="teacher@wcsd.org",
            email="teacher@wcsd.org",
            password="Teacher-Login-482!",
            first_name="Teacher",
            last_name="A",
        )
        student = User.objects.create_user(
            username="student@stu.wcsd.org",
            email="student@stu.wcsd.org",
            password="Student-Login-482!",
        )
        inactive = User.objects.create_user(
            username="inactive@wcsd.org",
            email="inactive@wcsd.org",
            password="Inactive-Login-482!",
            is_active=False,
        )
        User.objects.create_user(
            username="ungrouped@wcsd.org",
            email="ungrouped@wcsd.org",
            password="Ungrouped-Login-482!",
        )
        requester_group = Group.objects.get(name=HELPDESK_REQUESTER_GROUP)
        teacher.groups.add(requester_group)
        student.groups.add(requester_group)
        inactive.groups.add(requester_group)
        RequesterProfile.objects.create(
            user=teacher,
            default_building="High School",
            default_location="Room 214",
        )
        submitter.groups.add(Group.objects.get(name=HELPDESK_REQUEST_ON_BEHALF_GROUP))
        self.client.force_login(submitter)

        response = self.client.get(
            reverse("requester-directory"),
            HTTP_X_PORTAL_MODE="staff",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["requesters"],
            [
                {
                    "id": teacher.id,
                    "name": "Teacher A",
                    "email": "teacher@wcsd.org",
                    "building": "High School",
                    "location": "Room 214",
                }
            ],
        )

    def test_request_on_behalf_directory_requires_permission(self):
        requester = User.objects.create_user(
            username="requester@wcsd.org",
            email="requester@wcsd.org",
            password="Requester-Login-482!",
        )
        self.client.force_login(requester)

        response = self.client.get(
            reverse("requester-directory"),
            HTTP_X_PORTAL_MODE="staff",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"], "submit_for_permission_required")

    def test_submit_on_behalf_requires_group_membership(self):
        requester = User.objects.create_user(
            username="office@wcsd.org",
            email="office@wcsd.org",
            password="Main-Office-482!",
        )
        self.client.force_login(requester)

        denied = self.client.post(
            reverse("ticket-collection"),
            data=json.dumps({
                "title": "Projector shows no signal",
                "category": "Classroom Technology",
                "symptom": "Projector shows no signal",
                "building": "High School",
                "location": "Room 214",
                "submit_for": {"name": "Teacher A", "email": "teacher@wcsd.org"},
            }),
            content_type="application/json",
            HTTP_X_PORTAL_MODE="staff",
        )

        self.assertEqual(denied.status_code, 403)
        self.assertEqual(denied.json()["error"], "submit_for_permission_required")

    def test_technician_directory_drives_assignment(self):
        current = self.create_technician("current@wcsd.org", first_name="Current Tech")
        assigned = self.create_technician("assigned@wcsd.org", first_name="Assigned Tech")
        ticket = Ticket.objects.create(
            title="Projector issue",
            requester_name="Jamie Reed",
            requester_email="jreed@wcsd.org",
            category="Classroom Technology",
            building="High School",
            location="Room 214",
        )
        self.client.force_login(current)

        directory = self.client.get(
            reverse("technician-collection"), HTTP_X_PORTAL_MODE="tech"
        )
        changed = self.tech_patch_json(
            "ticket-detail", {"assignee_email": assigned.email}, args=[ticket.id]
        )

        self.assertEqual(directory.status_code, 200)
        self.assertEqual({item["email"] for item in directory.json()["technicians"]}, {current.email, assigned.email})
        self.assertEqual(changed.status_code, 200)
        ticket.refresh_from_db()
        self.assertEqual(ticket.assignee_name, "Assigned Tech")
        self.assertEqual(ticket.assignee_email, assigned.email)

    def test_guest_can_upload_and_download_an_allowed_attachment(self):
        ticket = Ticket.objects.create(
            title="Projector issue",
            requester_name="Jamie Reed",
            requester_email="jreed@wcsd.org",
            category="Classroom Technology",
            building="High School",
            location="Room 214",
        )
        ticket.set_guest_access_token("private-ticket-token")
        ticket.save()
        uploaded = SimpleUploadedFile("screen.png", b"fake-png-data", content_type="image/png")

        response = self.client.post(
            reverse("ticket-attachments", args=[ticket.id]),
            data={"files": uploaded},
            HTTP_X_GUEST_TOKEN="private-ticket-token",
        )

        self.assertEqual(response.status_code, 201)
        attachment = TicketAttachment.objects.get(ticket=ticket)
        self.assertEqual(attachment.original_name, "screen.png")
        denied = self.client.get(reverse("attachment-download", args=[attachment.id]))
        self.assertEqual(denied.status_code, 403)
        allowed = self.client.get(
            reverse("attachment-download", args=[attachment.id]),
            HTTP_X_GUEST_TOKEN="private-ticket-token",
        )
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(b"".join(allowed.streaming_content), b"fake-png-data")
        attachment.file.delete(save=False)

    def test_disallowed_attachment_type_is_rejected(self):
        requester = User.objects.create_user(
            username="requester@wcsd.org",
            email="requester@wcsd.org",
            password="Requester-Login-482!",
        )
        ticket = Ticket.objects.create(
            title="Projector issue",
            requester_name="Requester",
            requester_email=requester.email,
            requester_user=requester,
            category="Classroom Technology",
            building="High School",
            location="Room 214",
        )
        self.client.force_login(requester)
        uploaded = SimpleUploadedFile("malware.exe", b"not-an-executable")

        response = self.client.post(
            reverse("ticket-attachments", args=[ticket.id]), data={"files": uploaded}
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"], "attachment_type_not_allowed")

    def test_technician_can_publish_and_resolve_public_alert(self):
        tech = self.create_technician()
        self.client.force_login(tech)

        created = self.tech_post_json(
            "alert-collection",
            {
                "title": "Guest Wi-Fi interruption",
                "message": "IT is investigating intermittent connections.",
                "severity": "warning",
                "send_email": False,
            },
        )

        self.assertEqual(created.status_code, 201)
        alert = ServiceAlert.objects.get()
        public = self.client.get(reverse("alert-collection"))
        self.assertEqual(len(public.json()["alerts"]), 1)

        resolved = self.client.patch(
            reverse("alert-detail", args=[alert.id]),
            data=json.dumps({"active": False}),
            content_type="application/json",
            HTTP_X_PORTAL_MODE="tech",
        )
        self.assertEqual(resolved.status_code, 200)
        self.assertEqual(self.client.get(reverse("alert-collection")).json()["alerts"], [])

    @override_settings(
        TICKET_MAIL_MODE="gmail_smtp",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_HOST_USER="helpdesk@wcsd.org",
        EMAIL_HOST_PASSWORD="test-app-password",
        HELPDESK_FROM_EMAIL="helpdesk@wcsd.org",
        HELPDESK_REPLY_TO_EMAIL="helpdesk@wcsd.org",
    )
    def test_service_alert_can_email_registered_users(self):
        tech = self.create_technician()
        User.objects.create_user(
            username="requester@wcsd.org",
            email="requester@wcsd.org",
            password="Requester-Login-482!",
        )
        self.client.force_login(tech)

        response = self.tech_post_json(
            "alert-collection",
            {
                "title": "Internet outage",
                "message": "The district internet connection is unavailable.",
                "severity": "outage",
                "send_email": True,
                "email_audience": "registered",
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()["email_result"]["sent"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("requester@wcsd.org", mail.outbox[0].bcc)

    @override_settings(
        TICKET_MAIL_MODE="gmail_smtp",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_HOST_USER="helpdesk@wcsd.org",
        EMAIL_HOST_PASSWORD="test-app-password",
        HELPDESK_FROM_EMAIL="helpdesk@wcsd.org",
        HELPDESK_REPLY_TO_EMAIL="helpdesk@wcsd.org",
        PUBLIC_STAFF_PORTAL_URL="https://helpdesk.wcsd.org",
    )
    def test_guest_submission_emails_secure_ticket_link(self):
        response = self.post_json(
            "ticket-collection",
            {
                "title": "Projector shows no signal",
                "category": "Classroom Technology",
                "building": "High School",
                "location": "Room 214",
                "requester": {
                    "name": "Jamie Reed",
                    "email": "jreed@wcsd.org",
                },
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()["email_result"]["sent"])
        ticket = Ticket.objects.get()
        self.assertEqual(ticket.confirmation_email_status, "sent")
        self.assertEqual(ticket.get_guest_access_token(), response.json()["guest_token"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn(ticket.number, mail.outbox[0].subject)
        self.assertIn("View ticket:", mail.outbox[0].body)
        self.assertIn("https://helpdesk.wcsd.org/#ticket=", mail.outbox[0].body)
        self.assertIn(response.json()["guest_token"], mail.outbox[0].body)
        self.assertIn("View ticket", mail.outbox[0].alternatives[0].content)
        self.assertEqual(
            ticket.email_thread_root_id,
            mail.outbox[0].extra_headers["Message-ID"],
        )
        self.assertEqual(
            ticket.email_thread_last_message_id,
            mail.outbox[0].extra_headers["Message-ID"],
        )
        self.assertNotIn("In-Reply-To", mail.outbox[0].extra_headers)

    @override_settings(
        TICKET_MAIL_MODE="gmail_smtp",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_HOST_USER="helpdesk@wcsd.org",
        EMAIL_HOST_PASSWORD="test-app-password",
        HELPDESK_FROM_EMAIL="helpdesk@wcsd.org",
        HELPDESK_REPLY_TO_EMAIL="helpdesk@wcsd.org",
        PUBLIC_STAFF_PORTAL_URL="https://helpdesk.wcsd.org",
        PUBLIC_TECHNICIAN_PORTAL_URL="https://tech-helpdesk.wcsd.org",
    )
    def test_new_unassigned_ticket_alerts_active_helpdesk_staff(self):
        first_tech = self.create_technician(
            email="alex@wcsd.org",
            first_name="Alex",
            last_name="Morgan",
        )
        self.create_technician(
            email="casey@wcsd.org",
            first_name="Casey",
            last_name="Lee",
        )
        administrator = User.objects.create_user(
            username="helpdesk-admin@wcsd.org",
            email="helpdesk-admin@wcsd.org",
            password="Administrator-482!",
            is_staff=True,
        )
        administrator.groups.add(Group.objects.get(name=HELPDESK_ADMIN_GROUP))
        User.objects.create_superuser(
            username="global-admin@wcsd.org",
            email="global-admin@wcsd.org",
            password="Global-Administrator-482!",
        )
        inactive_tech = self.create_technician(email="inactive-tech@wcsd.org")
        inactive_tech.is_active = False
        inactive_tech.save(update_fields=["is_active"])
        reporter = User.objects.create_user(
            username="reporter@wcsd.org",
            email="reporter@wcsd.org",
            password="Reporter-Login-482!",
        )
        reporter.groups.add(Group.objects.get(name=HELPDESK_REPORT_VIEWER_GROUP))

        response = self.post_json(
            "ticket-collection",
            {
                "title": "Projector shows no signal",
                "category": "Classroom Technology",
                "building": "High School",
                "location": "Room 214",
                "requester": {
                    "name": "Jamie Reed",
                    "email": "jreed@wcsd.org",
                },
            },
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()["technician_alert_result"]["sent"])
        self.assertEqual(response.json()["technician_alert_result"]["recipient_count"], 4)
        self.assertEqual(len(mail.outbox), 2)
        alert = mail.outbox[1]
        ticket = Ticket.objects.get()
        self.assertEqual(alert.subject, f"New ticket {ticket.number} — High School")
        self.assertEqual(
            alert.bcc,
            [
                "alex@wcsd.org",
                "casey@wcsd.org",
                "global-admin@wcsd.org",
                "helpdesk-admin@wcsd.org",
            ],
        )
        self.assertNotIn(first_tech.email, alert.to)
        self.assertIn("High School has a new IT ticket", alert.body)
        self.assertIn("Room 214", alert.body)
        self.assertIn(
            f"https://tech-helpdesk.wcsd.org?ticket={ticket.id}",
            alert.body,
        )
        self.assertIn("Open ticket", alert.alternatives[0].content)

    @override_settings(
        TICKET_MAIL_MODE="gmail_smtp",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_HOST_USER="helpdesk@wcsd.org",
        EMAIL_HOST_PASSWORD="test-app-password",
        HELPDESK_FROM_EMAIL="helpdesk@wcsd.org",
        HELPDESK_REPLY_TO_EMAIL="helpdesk@wcsd.org",
    )
    def test_assigned_new_ticket_alerts_only_the_assignee(self):
        self.create_technician(email="another-tech@wcsd.org")
        ticket = Ticket.objects.create(
            title="Projector issue",
            requester_name="Jamie Reed",
            requester_email="jreed@wcsd.org",
            category="Classroom Technology",
            building="High School",
            location="Room 214",
            assignee_name="Alex Morgan",
            assignee_email="alex@wcsd.org",
        )

        result = send_new_ticket_notification(ticket)

        self.assertTrue(result["sent"])
        self.assertEqual(result["recipient_count"], 1)
        self.assertEqual(mail.outbox[0].bcc, ["alex@wcsd.org"])

    @override_settings(
        TICKET_MAIL_MODE="gmail_smtp",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_HOST_USER="helpdesk@wcsd.org",
        EMAIL_HOST_PASSWORD="test-app-password",
        HELPDESK_FROM_EMAIL="helpdesk@wcsd.org",
        HELPDESK_REPLY_TO_EMAIL="helpdesk@wcsd.org",
        PUBLIC_STAFF_PORTAL_URL="https://helpdesk.wcsd.org",
    )
    def test_chat_reply_continues_the_requester_email_thread(self):
        submission = self.post_json(
            "ticket-collection",
            {
                "title": "Projector shows no signal",
                "category": "Classroom Technology",
                "building": "High School",
                "location": "Room 214",
                "requester": {
                    "name": "Jamie Reed",
                    "email": "jreed@wcsd.org",
                },
            },
        )
        self.assertEqual(submission.status_code, 201)
        ticket = Ticket.objects.get()
        thread_root = mail.outbox[0].extra_headers["Message-ID"]
        tech = self.create_technician(first_name="Alex", last_name="Morgan")
        self.client.force_login(tech)

        reply = self.tech_post_json(
            "ticket-messages",
            {"body": "I will stop by during second period.", "visibility": "public"},
            args=[ticket.id],
        )

        self.assertEqual(reply.status_code, 201)
        self.assertEqual(len(mail.outbox), 2)
        reply_email = mail.outbox[1]
        self.assertEqual(reply_email.extra_headers["In-Reply-To"], thread_root)
        self.assertEqual(reply_email.extra_headers["References"], thread_root)
        self.assertNotEqual(reply_email.extra_headers["Message-ID"], thread_root)
        ticket.refresh_from_db()
        self.assertEqual(ticket.email_thread_root_id, thread_root)
        self.assertEqual(
            ticket.email_thread_last_message_id,
            reply_email.extra_headers["Message-ID"],
        )

    @override_settings(
        TICKET_MAIL_MODE="gmail_smtp",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_HOST_USER="helpdesk@wcsd.org",
        EMAIL_HOST_PASSWORD="test-app-password",
        HELPDESK_FROM_EMAIL="helpdesk@wcsd.org",
        HELPDESK_REPLY_TO_EMAIL="helpdesk@wcsd.org",
    )
    def test_public_technician_reply_is_emailed(self):
        tech = self.create_technician(
            first_name="Alex",
            last_name="Morgan",
        )
        ticket = Ticket.objects.create(
            title="Projector issue",
            requester_name="Jamie Reed",
            requester_email="jreed@wcsd.org",
            category="Classroom Technology",
            building="High School",
            location="Room 214",
        )
        self.client.force_login(tech)

        response = self.tech_post_json(
            "ticket-messages",
            {"body": "I will stop by during second period.", "visibility": "public"},
            args=[ticket.id],
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()["email_result"]["sent"])
        self.assertEqual(mail.outbox[0].to, ["jreed@wcsd.org"])
        self.assertIn("Alex Morgan via WCSD IT Help Desk", mail.outbox[0].from_email)
        self.assertIn("Alex Morgan is assigned to this ticket", mail.outbox[0].body)
        self.assertIn("Status: In Progress", mail.outbox[0].body)
        self.assertIn("View ticket:", mail.outbox[0].body)
        self.assertIn("View ticket", mail.outbox[0].alternatives[0].content)
        ticket.refresh_from_db()
        self.assertTrue(ticket.get_guest_access_token())
        self.assertEqual(ticket.assignee_name, "Alex Morgan")
        self.assertEqual(ticket.assignee_email, "tech@wcsd.org")
        self.assertEqual(ticket.status, Ticket.Status.IN_PROGRESS)
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(
        TICKET_MAIL_MODE="gmail_smtp",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_HOST_USER="helpdesk@wcsd.org",
        EMAIL_HOST_PASSWORD="test-app-password",
        HELPDESK_FROM_EMAIL="helpdesk@wcsd.org",
        HELPDESK_REPLY_TO_EMAIL="helpdesk@wcsd.org",
    )
    def test_only_first_technician_reply_auto_assigns(self):
        tech = self.create_technician(first_name="Alex", last_name="Morgan")
        ticket = Ticket.objects.create(
            title="Projector issue",
            requester_name="Jamie Reed",
            requester_email="jreed@wcsd.org",
            category="Classroom Technology",
            building="High School",
            location="Room 214",
            status=Ticket.Status.WAITING_REQUESTER,
        )
        TicketMessage.objects.create(
            ticket=ticket,
            author_name="Earlier Technician",
            author_email="earlier-tech@wcsd.org",
            body="This was the first technician reply.",
            visibility=TicketMessage.Visibility.PUBLIC,
            direction=TicketMessage.Direction.OUTBOUND,
        )
        self.client.force_login(tech)

        response = self.tech_post_json(
            "ticket-messages",
            {"body": "Here is another update.", "visibility": "public"},
            args=[ticket.id],
        )

        self.assertEqual(response.status_code, 201)
        ticket.refresh_from_db()
        self.assertEqual(ticket.assignee_name, "")
        self.assertEqual(ticket.assignee_email, "")
        self.assertEqual(ticket.status, Ticket.Status.IN_PROGRESS)

    @override_settings(
        TICKET_MAIL_MODE="gmail_smtp",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_HOST_USER="helpdesk@wcsd.org",
        EMAIL_HOST_PASSWORD="test-app-password",
        HELPDESK_FROM_EMAIL="helpdesk@wcsd.org",
        HELPDESK_REPLY_TO_EMAIL="helpdesk@wcsd.org",
        PUBLIC_TECHNICIAN_PORTAL_URL="https://tech-helpdesk.wcsd.org",
    )
    def test_requester_reply_emails_assigned_technician(self):
        requester = User.objects.create_user(
            username="requester@wcsd.org",
            email="requester@wcsd.org",
            password="Requester-Login-482!",
            first_name="Jamie Reed",
        )
        ticket = Ticket.objects.create(
            title="Projector issue",
            requester_name="Jamie Reed",
            requester_email=requester.email,
            requester_user=requester,
            category="Classroom Technology",
            building="High School",
            location="Room 214",
            assignee_name="Alex Morgan",
            assignee_email="alex@wcsd.org",
            status=Ticket.Status.WAITING_REQUESTER,
        )
        self.client.force_login(requester)

        response = self.client.post(
            reverse("ticket-messages", args=[ticket.id]),
            data=json.dumps({"body": "The projector is still blank."}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()["technician_notification_result"]["sent"])
        self.assertEqual(mail.outbox[0].to, ["alex@wcsd.org"])
        self.assertEqual(
            mail.outbox[0].subject,
            f"New message on ticket {ticket.number}: {ticket.title}",
        )
        self.assertIn("The projector is still blank.", mail.outbox[0].body)
        self.assertIn(
            f"https://tech-helpdesk.wcsd.org?ticket={ticket.id}",
            mail.outbox[0].body,
        )
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.NEEDS_ATTENTION)

    def test_technician_unread_count_clears_when_ticket_is_opened(self):
        tech = self.create_technician(first_name="Alex", last_name="Morgan")
        ticket = Ticket.objects.create(
            title="Projector issue",
            requester_name="Jamie Reed",
            requester_email="jreed@wcsd.org",
            category="Classroom Technology",
            building="High School",
            location="Room 214",
        )
        TicketMessage.objects.create(
            ticket=ticket,
            author_name="Jamie Reed",
            author_email="jreed@wcsd.org",
            body="The projector is blank.",
            direction=TicketMessage.Direction.INBOUND,
        )
        TicketMessage.objects.create(
            ticket=ticket,
            author_name="Jamie Reed",
            author_email="jreed@wcsd.org",
            body="It is still blank after restarting.",
            direction=TicketMessage.Direction.INBOUND,
        )
        self.client.force_login(tech)

        queue = self.client.get(
            reverse("ticket-collection"),
            HTTP_X_PORTAL_MODE="tech",
        )

        self.assertEqual(queue.status_code, 200)
        self.assertEqual(queue.json()["tickets"][0]["unread_message_count"], 1)

        detail = self.client.get(
            reverse("ticket-detail", args=[ticket.id]),
            HTTP_X_PORTAL_MODE="tech",
        )
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["unread_message_count"], 0)

        refreshed_queue = self.client.get(
            reverse("ticket-collection"),
            HTTP_X_PORTAL_MODE="tech",
        )
        self.assertEqual(
            refreshed_queue.json()["tickets"][0]["unread_message_count"],
            0,
        )

    @override_settings(
        TICKET_MAIL_MODE="gmail_smtp",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_HOST_USER="helpdesk@wcsd.org",
        EMAIL_HOST_PASSWORD="test-app-password",
        HELPDESK_FROM_EMAIL="helpdesk@wcsd.org",
        HELPDESK_REPLY_TO_EMAIL="helpdesk@wcsd.org",
    )
    def test_status_and_assignment_change_emails_requester(self):
        tech = self.create_technician(
            first_name="Alex",
            last_name="Morgan",
        )
        ticket = Ticket.objects.create(
            title="Projector issue",
            requester_name="Jamie Reed",
            requester_email="jreed@wcsd.org",
            category="Classroom Technology",
            building="High School",
            location="Room 214",
        )
        self.client.force_login(tech)

        response = self.tech_patch_json(
            "ticket-detail",
            {
                "status": Ticket.Status.WAITING_REQUESTER,
                "assignee_name": "Alex Morgan",
            },
            args=[ticket.id],
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["notification_result"]["sent"])
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[0].to, ["jreed@wcsd.org"])
        self.assertEqual(mail.outbox[1].to, ["tech@wcsd.org"])
        self.assertIn("Ticket assigned", mail.outbox[1].subject)
        self.assertIn("Ticket update: Waiting on Requester", mail.outbox[0].subject)
        self.assertIn("Ticket status changed to Waiting on Requester", mail.outbox[0].body)
        self.assertIn("Alex Morgan is now assigned", mail.outbox[0].body)
        update = TicketMessage.objects.get(ticket=ticket)
        self.assertEqual(update.visibility, TicketMessage.Visibility.PUBLIC)
        self.assertEqual(update.delivery_status, TicketMessage.DeliveryStatus.SENT)

    def test_missing_required_fields_are_reported(self):
        response = self.post_json(
            "ticket-collection",
            {
                "title": "Incomplete",
                "requester": {
                    "name": "Jamie Reed",
                    "email": "jreed@wcsd.org",
                },
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json()["fields"], ["category", "building", "location"]
        )


class SecurityGroupTests(TestCase):
    def setUp(self):
        ensure_helpdesk_security_groups()

    def test_security_groups_have_least_privilege_permissions(self):
        administrator = User.objects.create_user(
            username="manager@wcsd.org", email="manager@wcsd.org"
        )
        administrator.groups.add(Group.objects.get(name=HELPDESK_ADMIN_GROUP))
        technician = User.objects.create_user(
            username="technician@wcsd.org", email="technician@wcsd.org"
        )
        technician.groups.add(Group.objects.get(name=HELPDESK_TECHNICIAN_GROUP))

        self.assertTrue(administrator.has_perm("tickets.change_mailconfiguration"))
        self.assertTrue(administrator.has_perm("auth.change_user"))
        self.assertFalse(administrator.has_perm("auth.delete_user"))
        self.assertFalse(administrator.has_perm("tickets.delete_ticket"))
        self.assertTrue(technician.has_perm("tickets.change_ticket"))
        self.assertTrue(technician.has_perm("tickets.add_servicealert"))
        self.assertFalse(technician.has_perm("tickets.change_mailconfiguration"))
        self.assertFalse(technician.has_perm("auth.change_user"))
        self.assertEqual(
            Group.objects.get(name=HELPDESK_REQUESTER_GROUP).permissions.count(),
            0,
        )
        self.assertEqual(
            Group.objects.get(name=HELPDESK_REPORT_VIEWER_GROUP).permissions.count(),
            0,
        )
        self.assertEqual(
            Group.objects.get(name=HELPDESK_REQUEST_ON_BEHALF_GROUP).permissions.count(),
            0,
        )

    def test_technician_portal_access_requires_security_group(self):
        user = User.objects.create_user(
            username="flag-only@wcsd.org",
            email="flag-only@wcsd.org",
            password="Technician-482!",
            is_staff=True,
        )
        self.client.force_login(user)
        denied = self.client.get(
            reverse("technician-collection"), HTTP_X_PORTAL_MODE="tech"
        )
        self.assertEqual(denied.status_code, 403)

        user.groups.add(Group.objects.get(name=HELPDESK_TECHNICIAN_GROUP))
        allowed = self.client.get(
            reverse("technician-collection"), HTTP_X_PORTAL_MODE="tech"
        )
        self.assertEqual(allowed.status_code, 200)

    def test_report_viewer_gets_filtered_summary_and_aggregate_csv(self):
        reporter = User.objects.create_user(
            username="reporter@wcsd.org",
            email="reporter@wcsd.org",
            password="Reporter-Login-482!",
        )
        reporter.groups.add(Group.objects.get(name=HELPDESK_REPORT_VIEWER_GROUP))
        Ticket.objects.create(
            title="High school projector",
            requester_name="Teacher One",
            requester_email="one@wcsd.org",
            category="Classroom Technology",
            building="High School",
            location="Room 1",
            priority=Ticket.Priority.P2,
        )
        Ticket.objects.create(
            title="Middle school account",
            requester_name="Teacher Two",
            requester_email="two@wcsd.org",
            category="Account & Login",
            building="Middle School",
            location="Office",
            status=Ticket.Status.RESOLVED,
        )
        self.client.force_login(reporter)

        session = self.client.get(reverse("auth-session")).json()
        report = self.client.get(
            reverse("report-summary"),
            {"building": "High School"},
            HTTP_X_PORTAL_MODE="tech",
        )
        export = self.client.get(
            reverse("report-export"),
            {"building": "High School"},
            HTTP_X_PORTAL_MODE="tech",
        )

        self.assertEqual(session["role"], "report_viewer")
        self.assertTrue(session["capabilities"]["view_reports"])
        self.assertFalse(session["capabilities"]["submit_for_others"])
        self.assertEqual(report.status_code, 200)
        self.assertEqual(report.json()["metrics"]["total"], 1)
        self.assertEqual(report.json()["metrics"]["open"], 1)
        self.assertEqual(report.json()["filters"]["building"], "High School")
        self.assertEqual(export.status_code, 200)
        self.assertEqual(export["Content-Type"], "text/csv")
        self.assertIn(b"High School", export.content)
        self.assertNotIn(b"Teacher One", export.content)

    def test_request_on_behalf_group_exposes_only_that_capability(self):
        office = User.objects.create_user(
            username="office@wcsd.org",
            email="office@wcsd.org",
            password="Office-Login-482!",
        )
        office.groups.add(Group.objects.get(name=HELPDESK_REQUEST_ON_BEHALF_GROUP))
        self.client.force_login(office)

        session = self.client.get(reverse("auth-session")).json()

        self.assertEqual(session["role"], "requester")
        self.assertTrue(session["capabilities"]["submit_for_others"])
        self.assertFalse(session["capabilities"]["view_reports"])
        self.assertFalse(office.is_staff)


class MailConfigurationTests(TestCase):
    def test_app_password_is_encrypted_and_round_trips(self):
        configuration = MailConfiguration(
            enabled=True,
            username="helpdesk@wcsd.org",
            from_email="helpdesk@wcsd.org",
            reply_to_email="helpdesk@wcsd.org",
        )
        configuration.set_password("example-app-password")
        configuration.save()

        configuration.refresh_from_db()
        self.assertNotIn("example-app-password", configuration.encrypted_password)
        self.assertEqual(configuration.get_password(), "example-app-password")
        self.assertTrue(configuration.password_is_set)
        summary = mail_configuration_summary()
        self.assertTrue(summary["enabled"])
        self.assertEqual(summary["source"], "gui")

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_gui_configuration_can_send_test_email(self):
        configuration = MailConfiguration(
            enabled=True,
            username="helpdesk@wcsd.org",
            from_email="helpdesk@wcsd.org",
            reply_to_email="it@wcsd.org",
        )
        configuration.set_password("example-app-password")
        configuration.save()

        result = send_configuration_test("admin@wcsd.org")

        self.assertTrue(result["sent"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["admin@wcsd.org"])
        self.assertEqual(mail.outbox[0].reply_to, ["it@wcsd.org"])


class InboundMailTests(TestCase):
    def setUp(self):
        self.ticket = Ticket.objects.create(
            title="Projector shows no signal",
            requester_name="Jamie Reed",
            requester_email="jreed@wcsd.org",
            category="Classroom Technology",
            building="High School",
            location="Room 214",
            status=Ticket.Status.WAITING_REQUESTER,
        )

    def reply_bytes(
        self,
        sender="Jamie Reed <jreed@wcsd.org>",
        include_attachment=False,
        body=None,
    ):
        message = StandardEmailMessage()
        message["Subject"] = f"Re: [{self.ticket.number}] Projector shows no signal"
        message["From"] = sender
        message["To"] = "helpdesk@wcsd.org"
        message["Message-ID"] = "<requester-reply-42@example.test>"
        message.set_content(
            body
            or (
                "It is still happening in second period.\n\n"
                "On Thu, Jul 30, 2026 at 9:00 AM WCSD IT wrote:\n"
                "> Please check the projector input.\n"
            )
        )
        if include_attachment:
            message.add_attachment(
                b"example screenshot content",
                maintype="image",
                subtype="png",
                filename="projector.png",
            )
        return message.as_bytes()

    def test_inbound_reply_is_added_to_public_conversation(self):
        result = import_inbound_reply(self.reply_bytes(), mailbox_uid=42)

        self.assertEqual(result["status"], "imported")
        reply = TicketMessage.objects.get(ticket=self.ticket)
        self.assertEqual(reply.body, "It is still happening in second period.")
        self.assertEqual(reply.author_email, "jreed@wcsd.org")
        self.assertEqual(reply.direction, TicketMessage.Direction.INBOUND)
        self.assertEqual(reply.visibility, TicketMessage.Visibility.PUBLIC)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.NEEDS_ATTENTION)
        self.assertEqual(
            self.ticket.email_thread_root_id,
            "<requester-reply-42@example.test>",
        )
        self.assertEqual(
            self.ticket.email_thread_last_message_id,
            "<requester-reply-42@example.test>",
        )

        duplicate = import_inbound_reply(self.reply_bytes(), mailbox_uid=42)
        self.assertEqual(duplicate["status"], "duplicate")
        self.assertEqual(TicketMessage.objects.filter(ticket=self.ticket).count(), 1)

    def test_inbound_reply_rejects_a_different_sender(self):
        result = import_inbound_reply(
            self.reply_bytes(sender="Someone Else <someone@example.com>"),
            mailbox_uid=43,
        )

        self.assertEqual(result, {"status": "ignored", "reason": "sender_mismatch"})
        self.assertFalse(TicketMessage.objects.filter(ticket=self.ticket).exists())

    def test_inbound_reply_removes_wrapped_gmail_quote_header(self):
        result = import_inbound_reply(
            self.reply_bytes(
                body=(
                    "The issue is fixed now.\n\n"
                    "On Tue, Aug 4, 2026 at 1:50\u202fPM Karson via WCSD IT Help Desk <\n"
                    "support@wcsd.org> wrote:\n"
                    "> Previous help desk message.\n"
                )
            ),
            mailbox_uid=45,
        )

        self.assertEqual(result["status"], "imported")
        self.assertEqual(
            TicketMessage.objects.get(ticket=self.ticket).body,
            "The issue is fixed now.",
        )

    @override_settings(
        TICKET_MAIL_MODE="gmail_smtp",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_HOST_USER="helpdesk@wcsd.org",
        EMAIL_HOST_PASSWORD="test-app-password",
        HELPDESK_FROM_EMAIL="helpdesk@wcsd.org",
        HELPDESK_REPLY_TO_EMAIL="helpdesk@wcsd.org",
        PUBLIC_TECHNICIAN_PORTAL_URL="https://tech-helpdesk.wcsd.org",
    )
    def test_inbound_reply_imports_attachment_and_notifies_assignee(self):
        self.ticket.assignee_name = "Alex Morgan"
        self.ticket.assignee_email = "alex@wcsd.org"
        self.ticket.save(update_fields=["assignee_name", "assignee_email", "updated_at"])

        result = import_inbound_reply(
            self.reply_bytes(include_attachment=True), mailbox_uid=44
        )

        self.assertEqual(result["status"], "imported")
        attachment = TicketAttachment.objects.get(ticket=self.ticket)
        self.assertEqual(attachment.original_name, "projector.png")
        self.assertEqual(attachment.message_id, result["message_id"])
        self.assertEqual(mail.outbox[0].to, ["alex@wcsd.org"])
        self.assertEqual(
            mail.outbox[0].subject,
            f"New message on ticket {self.ticket.number}: {self.ticket.title}",
        )
        attachment.file.delete(save=False)

    @override_settings(
        TICKET_MAIL_MODE="gmail_smtp",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        EMAIL_HOST_USER="helpdesk@wcsd.org",
        EMAIL_HOST_PASSWORD="test-app-password",
        HELPDESK_FROM_EMAIL="helpdesk@wcsd.org",
        HELPDESK_REPLY_TO_EMAIL="helpdesk@wcsd.org",
        PUBLIC_STAFF_PORTAL_URL="https://helpdesk.wcsd.org",
    )
    def test_assigned_technician_can_reply_by_email(self):
        self.ticket.assignee_name = "Alex Morgan"
        self.ticket.assignee_email = "alex@wcsd.org"
        self.ticket.email_thread_root_id = "<request-root@example.test>"
        self.ticket.email_thread_last_message_id = "<request-latest@example.test>"
        self.ticket.save(
            update_fields=[
                "assignee_name",
                "assignee_email",
                "email_thread_root_id",
                "email_thread_last_message_id",
                "updated_at",
            ]
        )

        result = import_inbound_reply(
            self.reply_bytes(
                sender="Alex Morgan <alex@wcsd.org>",
                body=(
                    "I will stop by after lunch.\n\n"
                    "On Tue, Aug 4, 2026 at 2:10 PM WCSD Help Desk <\n"
                    "helpdesk@wcsd.org> wrote:\n"
                    "> New message from the requester.\n"
                ),
            ),
            mailbox_uid=46,
        )

        self.assertEqual(result["status"], "imported")
        self.assertEqual(result["reason"], "technician_reply")
        reply = TicketMessage.objects.get(ticket=self.ticket)
        self.assertEqual(reply.body, "I will stop by after lunch.")
        self.assertEqual(reply.author_name, "Alex Morgan")
        self.assertEqual(reply.direction, TicketMessage.Direction.OUTBOUND)
        self.assertEqual(reply.delivery_status, TicketMessage.DeliveryStatus.SENT)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.IN_PROGRESS)
        self.assertEqual(mail.outbox[0].to, ["jreed@wcsd.org"])
        self.assertIn("I will stop by after lunch.", mail.outbox[0].body)
        self.assertIn("View ticket:", mail.outbox[0].body)
        self.assertEqual(
            mail.outbox[0].extra_headers["In-Reply-To"],
            "<request-latest@example.test>",
        )
        self.assertEqual(
            mail.outbox[0].extra_headers["References"],
            "<request-root@example.test> <request-latest@example.test>",
        )

    def test_poll_worker_uses_saved_gmail_configuration(self):
        configuration = MailConfiguration(
            enabled=True,
            inbound_enabled=True,
            username="helpdesk@wcsd.org",
            from_email="helpdesk@wcsd.org",
            reply_to_email="helpdesk@wcsd.org",
        )
        configuration.set_password("example-app-password")
        configuration.save()
        raw_reply = self.reply_bytes()

        class FakeImap:
            def __init__(self, host, port, timeout):
                self.host = host
                self.port = port

            def login(self, username, password):
                return "OK", []

            def select(self, folder, readonly=False):
                return "OK", [b"1"]

            def uid(self, command, *args):
                if command == "search":
                    return "OK", [b"42"]
                return "OK", [(b"42 (BODY[])", raw_reply)]

            def logout(self):
                return "BYE", []

        with patch("tickets.inbound_mail.imaplib.IMAP4_SSL", FakeImap):
            result = poll_inbound_mail()

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["imported"], 1)
        configuration.refresh_from_db()
        self.assertEqual(configuration.last_inbound_uid, 42)
        self.assertIsNotNone(configuration.last_inbound_check)
        self.assertEqual(configuration.last_inbound_error, "")
