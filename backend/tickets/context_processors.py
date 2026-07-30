from .mailing import mail_configuration_summary


def helpdesk_admin_status(request):
    if not request.path.startswith("/admin/"):
        return {}
    return {"helpdesk_mail": mail_configuration_summary()}
