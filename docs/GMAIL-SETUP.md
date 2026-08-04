# Gmail setup

The help desk uses Gmail for outbound delivery and can optionally import requester replies through IMAP. It does not use Google for application sign-in.

## Configure it in Administration

1. Sign in to the technician portal as a global administrator.
2. Open **Administration**, then **Email configuration**.
3. Choose one of the delivery modes below, enter the settings, set **Public portal URL** to the staff-facing HTTPS hostname, enable delivery, and save.
4. Return to the Email configuration list, select the configuration, and choose **Send a test email to the configured mailbox** from the Actions menu.

No container rebuild or restart is required after saving. The password field is write-only: leave it blank during later edits to keep the saved credential, or select **Remove the saved credential** to clear it.

The Public portal URL is used for the **View ticket** button in submission confirmations and technician reply emails. Locally it is `http://localhost:8788`; before public use, replace it with the staff Cloudflare hostname such as `https://helpdesk.wcsd.org`.

## Optional inbound replies

Inbound reply import requires **Gmail mailbox (app password)** mode. In the same Email configuration page:

1. Enable **Import requester replies**.
2. Keep the IMAP host at `imap.gmail.com`, port `993`, SSL enabled, and folder `INBOX` unless the mailbox uses a different folder.
3. Save the configuration and watch **Last inbound check** and **Last inbound error**.

The `mail-worker` container polls the mailbox every 30 seconds. Messages are imported only when the subject contains a ticket number and the sender matches either the requester or the currently assigned technician. Duplicate Gmail messages are ignored, and quoted Gmail history is removed before the new response is added to the ticket.

Requester-facing ticket emails use standard `Message-ID`, `In-Reply-To`, and `References` headers so confirmations, portal replies, status changes, and email replies remain in the same Gmail conversation. Replies from the requester are imported as inbound messages. Replies from the currently assigned technician are imported as public technician responses and delivered to the requester.

New unassigned tickets alert every active Help Desk Technician, Help Desk Administrator, and global administrator with an email address. If a ticket is already assigned when created, only its assigned technician is notified.

## Option A: dedicated mailbox app password

Use a dedicated Google Workspace mailbox such as `helpdesk@wcsd.org`, not a personal administrator account.

Google requires 2-Step Verification before an app password can be created. Google also notes that app passwords are not always available for organization accounts, Advanced Protection accounts, or accounts whose second step uses security keys only. See [Google Account Help: Sign in with app passwords](https://support.google.com/accounts/answer/185833).

Use these Administration values:

- Mode: **Gmail mailbox (app password)**
- Host: `smtp.gmail.com`
- Port: `587`
- Use TLS: enabled
- Username: the full mailbox address
- From and Reply-to: `helpdesk@wcsd.org` (or the chosen WCSD mailbox)
- Gmail app password: the generated 16-character app password

## Option B: Google Workspace SMTP relay

For a server with a stable public outbound IP, the Workspace SMTP relay service avoids storing a mailbox app password. Configure a relay rule in Google Admin for the DMZ server's public egress IP, require TLS, and restrict allowed senders to the WCSD domain. Google's documentation states that relay transactions have a 100-recipient limit; the help desk batches alert messages at 75 recipients. See [Google Workspace Admin Help: Route outgoing SMTP relay messages through Google](https://support.google.com/a/answer/2956491).

Use these Administration values:

- Mode: **Google Workspace SMTP relay**
- Host: `smtp-relay.gmail.com`
- Port: `587`
- Use TLS: enabled
- Username and password: blank for an IP-authorized relay
- From and Reply-to: the approved WCSD sender address

## Credential encryption and deployment

Credentials saved through Administration are encrypted at rest. For production, set a long, stable `DJANGO_SECRET_KEY` before saving the first credential. For separation from the Django signing key, generate a Fernet key and set it as `MAIL_CREDENTIAL_KEY` in `.env`:

```powershell
docker-compose exec web python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Then recreate the web container once so it receives that key. Keep the key stable; changing either the active credential key or the fallback Django secret makes the stored app password unreadable, and it must then be entered again.

- Never paste an app password into source code or chat. Enter it only in the HTTPS Administration page.
- Revoke the app password immediately if the mailbox or server is compromised.
- Google revokes app passwords when the Google Account password changes, so generate and save a replacement afterward.
- Enable `COOKIE_SECURE=true` when every production portal request uses HTTPS.

Environment-based mail settings remain supported as a deployment fallback until a GUI configuration record is saved. After that first save, the GUI record is authoritative, including its enabled/disabled state.
