from django.urls import path

from . import views


urlpatterns = [
    path("config/", views.api_config, name="api-config"),
    path("lookups/", views.request_form_lookups, name="request-form-lookups"),
    path("auth/session/", views.auth_session, name="auth-session"),
    path("auth/register/", views.auth_register, name="auth-register"),
    path("auth/register/verify/", views.auth_register_verify, name="auth-register-verify"),
    path("auth/login/", views.auth_login, name="auth-login"),
    path("auth/logout/", views.auth_logout, name="auth-logout"),
    path("alerts/", views.alert_collection, name="alert-collection"),
    path("alerts/<int:alert_id>/", views.alert_detail, name="alert-detail"),
    path("requesters/directory/", views.requester_directory, name="requester-directory"),
    path("technicians/", views.technician_collection, name="technician-collection"),
    path("reports/summary/", views.report_summary, name="report-summary"),
    path("reports/export.csv", views.report_export, name="report-export"),
    path("tickets/", views.ticket_collection, name="ticket-collection"),
    path("tickets/<int:ticket_id>/", views.ticket_detail, name="ticket-detail"),
    path("tickets/<int:ticket_id>/messages/", views.ticket_messages, name="ticket-messages"),
    path("tickets/<int:ticket_id>/attachments/", views.ticket_attachments, name="ticket-attachments"),
    path("attachments/<int:attachment_id>/", views.attachment_download, name="attachment-download"),
]
