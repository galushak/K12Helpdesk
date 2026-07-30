# Account and mail architecture

## Account model

The application uses local Django accounts with five help-desk security groups:

- **Help Desk Requesters:** normal staff requester accounts. Successful email-PIN verification assigns this group automatically.
- **Help Desk Request on Behalf:** an add-on permission that exposes the searchable requester picker.
- **Help Desk Technicians:** operational ticket, assignment, reply, attachment, and service-alert access.
- **Help Desk Report Viewers:** aggregate reports and CSV exports only.
- **Help Desk Administrators:** help-desk configuration and user/group administration.

A Django superuser is the global administrator. Admin-created accounts receive no help-desk role until an administrator assigns a group. Technician/administrator group membership—not the raw `is_staff` checkbox—is the source of truth for technician access.

Requester sessions use a sliding 30-day expiration by default. Users can disable **Keep me signed in** on shared devices. Technician access should remain behind Cloudflare Access or an equivalent identity-aware proxy; the application role check is still required after that edge check.

## Registration and guest access

Self-registration is restricted to the configured exact district domain. The application emails a six-digit, expiring code and creates the account only after successful verification. Verification attempts and resends are rate limited.

Password-reset email is not implemented in V1. Administrators must reset a forgotten password.

Guests can submit through the separate guest origin. Guest submissions are rate limited and receive a private ticket link/token. The stored token is encrypted/hashed rather than exposed in normal ticket listings.

## Gmail ticket mailbox

Use a dedicated Google Workspace mailbox such as `helpdesk@wcsd.org`. `it@wcsd.org` can be an alias if it does not receive unrelated administrative or vendor correspondence.

Outbound mail supports:

- New-ticket confirmations and secure ticket buttons
- Technician public replies
- Assignment and status-change updates
- Service-alert broadcasts in privacy-preserving batches

Internal notes are never emailed.

When Gmail mailbox mode and inbound import are enabled, the mail worker checks IMAP and imports valid requester replies. The importer requires a ticket number in the message subject, accepts only the ticket requester address, ignores duplicates, and records polling errors in Administration.

Credentials entered in Administration are encrypted. Use a stable `MAIL_CREDENTIAL_KEY` in production; changing it makes the saved password unreadable.

## Deployment boundary

The staff, technician, and guest Nginx origins intentionally proxy different API routes. Use separate Cloudflare Tunnel hostnames or equivalent reverse-proxy routes and do not expose the Django application port directly.

Before production use:

- Replace all prototype Compose secrets in `.env`
- Configure public HTTPS portal URLs
- Set `COOKIE_SECURE=true`
- Protect the technician hostname with edge authentication
- Back up PostgreSQL and media volumes
- Decide whether the public guest origin needs additional Turnstile/WAF controls
