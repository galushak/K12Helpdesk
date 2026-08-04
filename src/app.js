const STORAGE_KEY = "wcsd-helpdesk-prototype-v1";
const PORTAL_MODE = ["staff", "tech", "guest"].includes(window.WCSD_PORTAL_MODE)
  ? window.WCSD_PORTAL_MODE
  : "staff";
const TECHNICIAN_ROLES = ["technician", "helpdesk_admin", "global_admin"];
const REPORT_ROLES = [...TECHNICIAN_ROLES, "report_viewer"];
const CURRENT_STAFF = {
  name: "Guest requester",
  email: "",
  building: "",
  location: "",
};
let CURRENT_TECH = "Technician";

let buildings = [
  "High School",
  "Middle School",
  "Elementary School",
  "District Office",
  "Transportation",
  "Other",
];

let categories = [
  "Account & Login",
  "Computer & Chromebook",
  "Printing",
  "Classroom Technology",
  "Network & Wi-Fi",
  "Software & Apps",
  "Other",
];

let symptomOptions = {
  "Account & Login": ["Cannot sign in", "Account is locked", "Password reset", "Need access or permission", "Multi-factor authentication problem", "Other account issue"],
  "Computer & Chromebook": ["Will not turn on", "Will not charge", "Screen or physical damage", "Running slowly or frozen", "Keyboard, mouse, or touchpad problem", "Other device problem"],
  Printing: ["Cannot print", "Paper jam", "Poor print quality", "Cannot scan", "Need a printer added", "Other printing problem"],
  "Classroom Technology": ["Projector shows no signal", "No classroom sound", "Document camera problem", "Interactive board problem", "Display or TV problem", "Other classroom technology"],
  "Network & Wi-Fi": ["Cannot connect to Wi-Fi", "Internet is slow", "Connection keeps dropping", "Website is blocked", "Multiple people are offline", "Other network problem"],
  "Software & Apps": ["Application will not open", "Application shows an error", "Need software installed", "Need access or a license", "Application needs an update", "Other application problem"],
  Other: ["General support request", "New equipment or access request", "Something is not working", "Not sure where this belongs"],
};

let deviceOptions = {
  "Computer & Chromebook": ["My staff laptop", "Student Chromebook", "Classroom computer", "Other device"],
  Printing: ["Classroom or office printer", "Copier", "Label printer", "Other printer"],
  "Classroom Technology": ["Projector or display", "Classroom computer", "Document camera", "Sound system", "Interactive board", "Other classroom equipment"],
};

let issueTypeRequiresDevice = Object.fromEntries(
  Object.keys(deviceOptions).map((issueType) => [issueType, true]),
);

const statuses = [
  "New",
  "Needs Attention",
  "In Progress",
  "Waiting on Requester",
  "Waiting on Vendor",
  "Resolved",
  "Closed",
];

const seedTickets = [
  {
    id: 1042,
    title: "Projector shows no signal",
    requester: { name: "Jamie Reed", email: "jreed@wcsd.org" },
    category: "Classroom Technology",
    building: "High School",
    location: "Room 214",
    impact: "Classroom",
    status: "In Progress",
    priority: "P2",
    assignee: "Karson Galusha",
    updated: "12 min",
    channel: "Portal",
    details: "The projector turns on, but it says No Signal. I restarted the classroom computer and checked that the HDMI cable is connected.",
    deviceType: "Classroom projector",
    assetTag: "",
    attachments: ["projector-screen.jpg"],
    messages: [
      {
        author: "Jamie Reed",
        role: "requester",
        kind: "public",
        time: "Today, 8:12 AM",
        body: "The projector turns on, but it says No Signal. I restarted the classroom computer and checked that the HDMI cable is connected.",
      },
      {
        author: "Karson Galusha",
        role: "technician",
        kind: "internal",
        time: "Today, 8:18 AM",
        body: "Likely input selection or wall-plate connection. Checking during first period planning time.",
      },
    ],
  },
  {
    id: 1041,
    title: "Cannot sign in to PowerSchool",
    requester: { name: "Lisa Morgan", email: "lmorgan@wcsd.org" },
    category: "Account & Login",
    building: "Middle School",
    location: "Main Office",
    impact: "Individual",
    status: "New",
    priority: "P3",
    assignee: "Unassigned",
    updated: "25 min",
    channel: "Email",
    details: "PowerSchool says my account is locked. I can still sign in to my district email.",
    deviceType: "",
    assetTag: "",
    attachments: [],
    messages: [
      {
        author: "Lisa Morgan",
        role: "requester",
        kind: "public",
        time: "Today, 7:59 AM",
        body: "PowerSchool says my account is locked. I can still sign in to my district email.",
      },
    ],
  },
  {
    id: 1040,
    title: "Front office copier leaves black stripe",
    requester: { name: "Omar Phillips", email: "ophillips@wcsd.org" },
    category: "Printing",
    building: "Elementary School",
    location: "Front Office",
    impact: "Several people",
    status: "Waiting on Requester",
    priority: "P3",
    assignee: "Karson Galusha",
    updated: "42 min",
    channel: "Portal",
    details: "Every page from the front office copier has a thick black stripe down the right side.",
    deviceType: "Copier",
    assetTag: "ES-COPIER-01",
    attachments: ["sample-page.pdf"],
    messages: [
      {
        author: "Omar Phillips",
        role: "requester",
        kind: "public",
        time: "Today, 7:30 AM",
        body: "Every page from the front office copier has a thick black stripe down the right side.",
      },
      {
        author: "Karson Galusha",
        role: "technician",
        kind: "public",
        time: "Today, 7:47 AM",
        body: "Does the stripe appear when making a copy directly at the machine, or only when printing from a computer?",
      },
    ],
  },
  {
    id: 1039,
    title: "Install testing browser on lab computers",
    requester: { name: "Jamie Reed", email: "jreed@wcsd.org" },
    category: "Software & Apps",
    building: "High School",
    location: "Computer Lab 2",
    impact: "Several people",
    status: "Resolved",
    priority: "P4",
    assignee: "Karson Galusha",
    updated: "Yesterday",
    channel: "Portal",
    details: "We need the state testing browser available on the lab computers before next Tuesday.",
    deviceType: "Desktop computer",
    assetTag: "",
    attachments: [],
    messages: [
      {
        author: "Jamie Reed",
        role: "requester",
        kind: "public",
        time: "Yesterday, 9:10 AM",
        body: "We need the state testing browser available on the lab computers before next Tuesday.",
      },
      {
        author: "Karson Galusha",
        role: "technician",
        kind: "public",
        time: "Yesterday, 2:35 PM",
        body: "The testing browser is installed and verified on all 28 lab computers. I am marking this resolved.",
      },
    ],
  },
  {
    id: 1038,
    title: "Wi-Fi disconnecting in east hallway",
    requester: { name: "Megan Davis", email: "mdavis@wcsd.org" },
    category: "Network & Wi-Fi",
    building: "High School",
    location: "East Hallway, Rooms 118–124",
    impact: "Several people",
    status: "Needs Attention",
    priority: "P2",
    assignee: "Unassigned",
    updated: "1 hr",
    channel: "Email",
    details: "Several teachers report their laptops disconnecting while moving between rooms 118 and 124.",
    deviceType: "Staff laptops",
    assetTag: "",
    attachments: [],
    messages: [
      {
        author: "Megan Davis",
        role: "requester",
        kind: "public",
        time: "Today, 7:08 AM",
        body: "Several teachers report their laptops disconnecting while moving between rooms 118 and 124.",
      },
      {
        author: "System",
        role: "technician",
        kind: "internal",
        time: "Today, 7:08 AM",
        body: "Impact response indicates multiple users. Suggested priority: P2.",
      },
    ],
  },
  {
    id: 1037,
    title: "Document camera image is blurry",
    requester: { name: "Rachel Kim", email: "rkim@wcsd.org" },
    category: "Classroom Technology",
    building: "Middle School",
    location: "Room 306",
    impact: "Individual",
    status: "Resolved",
    priority: "P4",
    assignee: "Alex Morgan",
    updated: "Mon",
    channel: "Portal",
    details: "The document camera image is blurry even after using autofocus.",
    deviceType: "Document camera",
    assetTag: "MS-DC-306",
    attachments: [],
    messages: [
      {
        author: "Rachel Kim",
        role: "requester",
        kind: "public",
        time: "Monday, 10:15 AM",
        body: "The document camera image is blurry even after using autofocus.",
      },
      {
        author: "Alex Morgan",
        role: "technician",
        kind: "public",
        time: "Monday, 11:04 AM",
        body: "The protective film was still on the replacement camera lens. It has been removed and the picture is clear now.",
      },
    ],
  },
];

function freshState() {
  return {
    version: 1,
    tickets: JSON.parse(JSON.stringify(seedTickets)),
    nextId: 1043,
  };
}

function loadState() {
  try {
    const stored = JSON.parse(localStorage.getItem(STORAGE_KEY));
    if (stored?.version === 1 && Array.isArray(stored.tickets)) return stored;
  } catch (error) {
    console.warn("Could not load prototype state", error);
  }
  return freshState();
}

let state = { version: 2, tickets: [] };
let activeRole = PORTAL_MODE;
let activeStaffPage = "new";
let activeFilter = "unassigned";
let selectedTicketId = null;
let lastSubmittedTicketId = null;
let composerMode = "public";
let toastTimer = null;
let currentSession = { authenticated: false, role: "guest" };
let lastGuestToken = sessionStorage.getItem("wcsd-last-guest-token") || "";
let serviceAlerts = [];
let mailConfiguration = { enabled: false, mode: "disabled", from_email: "" };
let technicians = [];
let requesterDirectory = [];
let selectedSubmitForRequesterId = null;
let advancedFilters = { priority: "", building: "", category: "" };

const staffApp = document.getElementById("staff-app");
const techApp = document.getElementById("tech-app");
const staffAccountGate = document.getElementById("staff-account-gate");
const requestForm = document.getElementById("request-form");
const categoryInput = document.getElementById("category");
const symptomInput = document.getElementById("symptom");
const deviceFields = document.getElementById("device-fields");
const deviceTypeInput = document.getElementById("device-type");
const attachmentsInput = document.getElementById("attachments");
const fileList = document.getElementById("file-list");
const ticketSearch = document.getElementById("ticket-search");
const buildingInput = document.getElementById("building");
const locationInput = document.getElementById("location");

function saveState() {
  // Persistence is handled by the Django/PostgreSQL API.
}

function getCookie(name) {
  return document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(`${name}=`))
    ?.slice(name.length + 1) || "";
}

async function apiFetch(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});
  if (options.body && !(options.body instanceof FormData)) headers.set("Content-Type", "application/json");
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) headers.set("X-CSRFToken", decodeURIComponent(getCookie("csrftoken")));
  const response = await fetch(path, { ...options, method, headers, credentials: "same-origin" });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(payload.error || `Request failed (${response.status})`);
    error.payload = payload;
    error.status = response.status;
    throw error;
  }
  return payload;
}

function formatTime(value) {
  if (!value) return "Just now";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(date);
}

function normalizeMessage(message, requesterEmail) {
  return {
    id: message.id,
    author: message.author_name,
    role: message.direction === "outbound" || message.author_email !== requesterEmail ? "technician" : "requester",
    kind: message.visibility === "internal" ? "internal" : "public",
    time: formatTime(message.created_at),
    body: message.body,
  };
}

function normalizeTicket(ticket) {
  return {
    id: ticket.id,
    number: ticket.number,
    title: ticket.title,
    requester: ticket.requester,
    requesterType: ticket.requester_type,
    category: ticket.category,
    symptom: ticket.symptom,
    building: ticket.building,
    location: ticket.location,
    impact: ticket.impact,
    status: ticket.status_label,
    statusKey: ticket.status,
    priority: ticket.priority,
    assignee: ticket.assignee?.name || "Unassigned",
    assigneeEmail: ticket.assignee?.email || "",
    updated: formatTime(ticket.updated_at),
    unreadMessageCount: Number(ticket.unread_message_count || 0),
    channel: ticket.channel === "portal" ? "Portal" : ticket.channel,
    details: ticket.details,
    deviceType: ticket.device_type,
    assetTag: ticket.asset_tag,
    attachments: (ticket.attachments || []).map((attachment) => ({
      id: attachment.id,
      name: attachment.name,
      size: attachment.size,
      uploadedBy: attachment.uploaded_by,
      downloadUrl: attachment.download_url,
    })),
    submittedBy: ticket.submitted_by,
    messages: (ticket.messages || []).map((message) => normalizeMessage(message, ticket.requester.email)),
  };
}

async function loadTickets() {
  const payload = await apiFetch("/api/tickets/");
  state.tickets = payload.tickets.map(normalizeTicket);
  return state.tickets;
}

async function loadTechnicians() {
  const payload = await apiFetch("/api/technicians/");
  technicians = payload.technicians.filter((technician) => technician.email);
  return technicians;
}

async function loadTicketDetail(ticketId, guestToken = "") {
  const headers = guestToken ? { "X-Guest-Token": guestToken } : {};
  const payload = await apiFetch(`/api/tickets/${ticketId}/`, { headers });
  const ticket = normalizeTicket(payload);
  const index = state.tickets.findIndex((item) => item.id === ticket.id);
  if (index >= 0) state.tickets[index] = ticket;
  else state.tickets.push(ticket);
  return ticket;
}

function linkedTicketTarget() {
  const query = new URLSearchParams(window.location.search);
  const fragment = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  const ticketId = Number(fragment.get("ticket") || query.get("ticket"));
  if (!Number.isInteger(ticketId) || ticketId <= 0) return null;
  return { ticketId, token: fragment.get("token") || "" };
}

async function openLinkedTicket() {
  if (!["staff", "guest"].includes(PORTAL_MODE)) return false;
  const target = linkedTicketTarget();
  if (!target) return false;
  if (!target.token && !currentSession.authenticated) {
    openAccountModal("login");
    showToast("Sign in to view the ticket from your email.");
    return false;
  }
  if (target.token) {
    lastGuestToken = target.token;
    lastSubmittedTicketId = target.ticketId;
    sessionStorage.setItem("wcsd-last-guest-token", target.token);
  }
  try {
    await loadTicketDetail(target.ticketId, target.token);
    selectedTicketId = target.ticketId;
    showStaffPage("detail", target.ticketId);
    window.history.replaceState({}, "", window.location.pathname);
    return true;
  } catch (error) {
    showToast("This ticket link is invalid or no longer active.");
    return false;
  }
}

function normalizeAlert(alert) {
  return {
    id: alert.id,
    title: alert.title,
    message: alert.message,
    severity: alert.severity,
    severityLabel: alert.severity_label,
    active: alert.active,
    startsAt: alert.starts_at,
    endsAt: alert.ends_at,
    createdAt: alert.created_at,
    createdBy: alert.created_by || "System",
    emailAudience: alert.email_audience || "none",
    emailAudienceLabel: alert.email_audience_label || "Banner only",
    emailStatus: alert.email_status || "not_requested",
    emailStatusLabel: alert.email_status_label || "Not requested",
    emailRecipientCount: alert.email_recipient_count || 0,
    emailError: alert.email_error || "",
  };
}

async function loadAlerts() {
  const payload = await apiFetch("/api/alerts/");
  serviceAlerts = payload.alerts.map(normalizeAlert);
  if (payload.mail) mailConfiguration = payload.mail;
  renderServiceAlerts();
  renderAlertManagement();
  return serviceAlerts;
}

function renderServiceAlerts() {
  const container = document.getElementById("service-alerts");
  const activeAlerts = serviceAlerts.filter((alert) => alert.active);
  container.hidden = activeAlerts.length === 0;
  container.innerHTML = activeAlerts
    .map(
      (alert) => `
        <aside class="service-alert severity-${escapeHtml(alert.severity)}" aria-label="${escapeHtml(alert.severityLabel)}">
          <span class="status-dot"></span>
          <div>
            <strong>${escapeHtml(alert.title)}</strong>
            <p>${escapeHtml(alert.message)}</p>
          </div>
        </aside>`,
    )
    .join("");
  document.getElementById("active-alert-count").textContent = activeAlerts.length;
}

function alertEmailSummary(alert) {
  if (alert.emailStatus === "sent") return `Emailed to ${alert.emailRecipientCount} recipient${alert.emailRecipientCount === 1 ? "" : "s"}`;
  if (alert.emailStatus === "failed") return `Email failed${alert.emailError ? `: ${alert.emailError}` : ""}`;
  return "Banner only";
}

function renderAlertManagement() {
  const list = document.getElementById("alert-management-list");
  if (!list) return;
  const mailChip = document.getElementById("mail-config-chip");
  mailChip.classList.toggle("configured", Boolean(mailConfiguration.enabled));
  mailChip.textContent = mailConfiguration.enabled
    ? `Email ready · ${mailConfiguration.from_email}`
    : "Email not configured · banners still work";
  list.innerHTML = serviceAlerts.length
    ? serviceAlerts
        .map(
          (alert) => `
            <article class="alert-management-item ${alert.active ? "" : "inactive"}">
              <div class="alert-management-topline">
                <span class="alert-severity-pill">${escapeHtml(alert.severityLabel)}</span>
                <span class="alert-state-pill ${alert.active ? "" : "inactive"}">${alert.active ? "Active" : "Resolved"}</span>
              </div>
              <h4>${escapeHtml(alert.title)}</h4>
              <p>${escapeHtml(alert.message)}</p>
              <div class="alert-management-actions">
                <span class="alert-management-meta">${escapeHtml(alertEmailSummary(alert))} · ${escapeHtml(formatTime(alert.createdAt))}</span>
                ${alert.active ? `<button class="resolve-alert-button" type="button" data-resolve-alert="${alert.id}">Resolve</button>` : ""}
              </div>
            </article>`,
        )
        .join("")
    : '<div class="empty-queue">No service alerts have been published.</div>';

  list.querySelectorAll("[data-resolve-alert]").forEach((button) => {
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await apiFetch(`/api/alerts/${button.dataset.resolveAlert}/`, {
          method: "PATCH",
          body: JSON.stringify({ active: false }),
        });
        await loadAlerts();
        showToast("Service alert resolved and removed from the staff portal.");
      } catch (error) {
        button.disabled = false;
        showToast(readableError(error));
      }
    });
  });
}

function escapeHtml(value = "") {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function statusClass(status) {
  return `status-${status.toLowerCase().replaceAll(" ", "-")}`;
}

function ticketNumber(id) {
  return state.tickets.find((ticket) => ticket.id === Number(id))?.number || `WCSD-${String(id).padStart(4, "0")}`;
}

function showToast(message) {
  const toast = document.getElementById("toast");
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("show"), 2600);
}

function priorityForImpact(impact) {
  if (impact === "Building") return "P1";
  if (impact === "Classroom" || impact === "Several people") return "P2";
  return "P3";
}

function setRole(role) {
  activeRole = PORTAL_MODE;
  const hasPrivateLink = Boolean(linkedTicketTarget()?.token);
  const canUseStaffApp = PORTAL_MODE === "guest"
    || (PORTAL_MODE === "staff" && (currentSession.authenticated || hasPrivateLink));
  staffApp.hidden = !canUseStaffApp;
  staffAccountGate.hidden = !(PORTAL_MODE === "staff" && !currentSession.authenticated && !hasPrivateLink);
  techApp.hidden = PORTAL_MODE !== "tech";
  document.querySelectorAll("[data-role]").forEach((button) => {
    button.classList.toggle("active", button.dataset.role === PORTAL_MODE);
  });
  if (PORTAL_MODE === "tech") {
    renderTechWorkspace();
  } else if (canUseStaffApp) {
    renderStaffNavigation();
    showStaffPage(activeStaffPage);
  }
}

function showStaffPage(page, ticketId = null) {
  activeStaffPage = page;
  document.querySelectorAll(".staff-page").forEach((section) => {
    section.hidden = section.id !== `staff-${page}`;
  });
  document.querySelectorAll(".staff-nav-button").forEach((button) => {
    button.classList.toggle("active", button.dataset.staffPage === page || (page === "detail" && button.dataset.staffPage === "tickets"));
  });
  if (page === "tickets") renderMyTickets();
  if (page === "detail") renderStaffTicketDetail(ticketId ?? selectedTicketId);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function renderStaffNavigation() {
  const mine = currentSession.authenticated
    ? state.tickets.filter((ticket) => !["Closed"].includes(ticket.status))
    : [];
  document.getElementById("my-ticket-count").textContent = mine.length;
}

function applySessionToUi() {
  const signedIn = Boolean(currentSession.authenticated) && PORTAL_MODE !== "guest";
  const guestActions = document.getElementById("guest-account-actions");
  const userChip = document.getElementById("staff-user-chip");
  const myRequests = document.getElementById("my-requests-nav");
  const guestIntake = document.getElementById("guest-intake");
  const signedInRequester = document.getElementById("signed-in-requester");
  const guestName = document.getElementById("guest-name");
  const guestEmail = document.getElementById("guest-email");

  if (["staff", "guest"].includes(PORTAL_MODE)) {
    const guestPortal = PORTAL_MODE === "guest";
    const hasPrivateLink = Boolean(linkedTicketTarget()?.token);
    guestActions.hidden = guestPortal || signedIn;
    userChip.hidden = !signedIn;
    myRequests.hidden = guestPortal || !signedIn;
    document.getElementById("staff-navigation").hidden = guestPortal;
    guestIntake.hidden = !guestPortal || signedIn;
    signedInRequester.hidden = !signedIn;
    guestName.required = guestPortal && !signedIn;
    guestEmail.required = guestPortal && !signedIn;
    staffAccountGate.hidden = !(PORTAL_MODE === "staff" && !signedIn && !hasPrivateLink);
    staffApp.hidden = PORTAL_MODE === "staff" && !signedIn && !hasPrivateLink;
    document.getElementById("submit-for-toggle").hidden = !signedIn
      || guestPortal
      || !currentSession.capabilities?.submit_for_others;
    if (signedIn) {
      CURRENT_STAFF.name = currentSession.name;
      CURRENT_STAFF.email = currentSession.email;
      CURRENT_STAFF.building = currentSession.building || "";
      CURRENT_STAFF.location = currentSession.location || "";
      buildingInput.value = CURRENT_STAFF.building;
      locationInput.value = CURRENT_STAFF.location;
      document.getElementById("staff-user-name").textContent = currentSession.name;
      document.getElementById("staff-user-email").textContent = currentSession.email;
      document.getElementById("staff-avatar").textContent = currentSession.name.split(/\s+/).map((part) => part[0]).join("").slice(0, 2).toUpperCase();
      document.getElementById("requester-summary-name").textContent = currentSession.name;
      document.getElementById("requester-summary-email").textContent = currentSession.email;
    }
  }

  if (PORTAL_MODE === "tech") {
    const portalAccess = signedIn && REPORT_ROLES.includes(currentSession.role);
    const reportOnly = currentSession.role === "report_viewer";
    document.getElementById("tech-login-gate").hidden = portalAccess;
    techApp.hidden = !portalAccess;
    document.getElementById("tech-session-label").hidden = !portalAccess;
    document.getElementById("tech-logout").hidden = !portalAccess;
    document.getElementById("reset-demo").hidden = !portalAccess || reportOnly;
    document.getElementById("queue-filters").hidden = reportOnly;
    document.getElementById("alerts-link").hidden = reportOnly;
    document.getElementById("admin-link").hidden = reportOnly;
    document.getElementById("tech-workspace").hidden = reportOnly;
    document.getElementById("reports-modal-close").hidden = reportOnly;
    if (portalAccess) {
      CURRENT_TECH = currentSession.name;
      const roleLabel = currentSession.role === "global_admin"
        ? "Global admin"
        : currentSession.role === "helpdesk_admin"
          ? "Help desk admin"
          : currentSession.role === "report_viewer"
            ? "Report viewer"
            : "Technician";
      document.getElementById("tech-session-label").textContent = `${currentSession.name} · ${roleLabel}`;
    }
  }
}

function renderMyTickets() {
  const list = document.getElementById("my-ticket-list");
  const mine = state.tickets
    .sort((a, b) => b.id - a.id);

  list.innerHTML = mine.length
    ? mine
        .map(
          (ticket) => `
            <button class="my-ticket-row" type="button" data-my-ticket="${ticket.id}">
              <span class="ticket-number">${ticketNumber(ticket.id)}</span>
              <span><strong>${escapeHtml(ticket.title)}</strong><small>${escapeHtml(ticket.category)} · ${escapeHtml(ticket.building)} · Updated ${escapeHtml(ticket.updated)}</small></span>
              <span class="status-pill ${statusClass(ticket.status)}">${escapeHtml(ticket.status)}</span>
            </button>`,
        )
        .join("")
    : '<div class="empty-queue">You have not submitted any requests yet.</div>';

  list.querySelectorAll("[data-my-ticket]").forEach((button) => {
    button.addEventListener("click", async () => {
      selectedTicketId = Number(button.dataset.myTicket);
      await loadTicketDetail(selectedTicketId);
      showStaffPage("detail", selectedTicketId);
    });
  });
}

function renderMessages(ticket, includeInternal = false) {
  return ticket.messages
    .filter((message) => includeInternal || message.kind !== "internal")
    .map(
      (message) => `
        <article class="message ${message.role === "technician" ? "technician" : "requester"} ${message.kind === "internal" ? "internal" : ""}">
          <header class="message-header">
            <strong>${escapeHtml(message.author)}${message.kind === "internal" ? '<span class="message-kind">Internal note</span>' : ""}</strong>
            <time>${escapeHtml(message.time)}</time>
          </header>
          <p>${escapeHtml(message.body)}</p>
        </article>`,
    )
    .join("");
}

function formatFileSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function renderAttachments(ticket, guestToken = "") {
  if (!ticket.attachments.length) return '<span class="muted-value">None</span>';
  return ticket.attachments.map((attachment) => {
    const separator = attachment.downloadUrl.includes("?") ? "&" : "?";
    const href = guestToken
      ? `${attachment.downloadUrl}${separator}token=${encodeURIComponent(guestToken)}`
      : attachment.downloadUrl;
    return `<a class="attachment-link" href="${escapeHtml(href)}" target="_blank" rel="noopener">${escapeHtml(attachment.name)} <small>${escapeHtml(formatFileSize(attachment.size))}</small></a>`;
  }).join("");
}

function renderStaffTicketDetail(ticketId) {
  const ticket = state.tickets.find((item) => item.id === Number(ticketId));
  const container = document.getElementById("staff-ticket-detail");
  const accountOwnsTicket = currentSession.authenticated && (
    ticket?.requester.email === currentSession.email
    || ticket?.submittedBy?.email === currentSession.email
  );
  const guestOwnsTicket = ticket?.id === lastSubmittedTicketId && Boolean(lastGuestToken);
  if (!ticket || (!accountOwnsTicket && !guestOwnsTicket)) {
    container.innerHTML = '<div class="empty-queue">Sign in or use the private link from your confirmation email to view this request.</div>';
    return;
  }
  selectedTicketId = ticket.id;
  const canReply = !["Closed"].includes(ticket.status);
  container.innerHTML = `
    <article class="request-detail-card">
      <header class="request-detail-header">
        <span class="ticket-number">${ticketNumber(ticket.id)}</span>
        <h1>${escapeHtml(ticket.title)}</h1>
        <div class="ticket-meta-row">
          <span class="status-pill ${statusClass(ticket.status)}">${escapeHtml(ticket.status)}</span>
          <span class="meta-text">${escapeHtml(ticket.category)}</span>
          <span class="meta-text">${escapeHtml(ticket.building)} · ${escapeHtml(ticket.location)}</span>
          ${ticket.assignee !== "Unassigned" ? `<span class="meta-text">Assigned to ${escapeHtml(ticket.assignee)}</span>` : ""}
        </div>
      </header>
      ${ticket.attachments.length ? `<div class="detail-attachments"><strong>Attachments</strong>${renderAttachments(ticket, guestOwnsTicket ? lastGuestToken : "")}</div>` : ""}
      <div class="conversation">${renderMessages(ticket, false)}</div>
      ${
        canReply
          ? `<form class="staff-reply" id="staff-reply-form">
              <label class="field-stack" for="staff-reply-text"><strong>Add a reply</strong>
                <textarea id="staff-reply-text" rows="3" required placeholder="Add information or answer the technician…"></textarea>
              </label>
              <button class="primary-button" type="submit">Send reply</button>
            </form>`
          : ""
      }
    </article>`;

  const replyForm = document.getElementById("staff-reply-form");
  replyForm?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const textarea = document.getElementById("staff-reply-text");
    const body = textarea.value.trim();
    if (!body) return;
    const headers = guestOwnsTicket ? { "X-Guest-Token": lastGuestToken } : {};
    await apiFetch(`/api/tickets/${ticket.id}/messages/`, {
      method: "POST",
      headers,
      body: JSON.stringify({ body }),
    });
    await loadTicketDetail(ticket.id, guestOwnsTicket ? lastGuestToken : "");
    renderStaffTicketDetail(ticket.id);
    renderStaffNavigation();
    showToast("Your reply was added to the ticket.");
  });
}

function requesterDirectoryLabel(requester) {
  return `${requester.name} - ${requester.email}`;
}

function selectedSubmitForRequester() {
  const requester = requesterDirectory.find((item) => item.id === selectedSubmitForRequesterId) || null;
  if (!requester) return null;
  const value = document.getElementById("submit-for-person").value.trim();
  return value === requesterDirectoryLabel(requester) ? requester : null;
}

function validateSubmitForRequester() {
  const input = document.getElementById("submit-for-person");
  const requester = selectedSubmitForRequester();
  input.setCustomValidity(input.value.trim() && !requester ? "Choose a requester account from the list." : "");
  return requester;
}

function setRequesterOptionsOpen(open) {
  const input = document.getElementById("submit-for-person");
  const toggle = document.getElementById("requester-combobox-toggle");
  document.getElementById("submit-for-options").hidden = !open;
  input.setAttribute("aria-expanded", String(open));
  toggle.setAttribute("aria-expanded", String(open));
  toggle.textContent = open ? "⌃" : "⌄";
}

function renderRequesterOptions(query = "") {
  const normalizedQuery = query.trim().toLowerCase();
  const matches = requesterDirectory.filter((requester) => (
    !normalizedQuery
    || requester.name.toLowerCase().includes(normalizedQuery)
    || requester.email.toLowerCase().includes(normalizedQuery)
  ));
  const options = document.getElementById("submit-for-options");
  options.innerHTML = matches.length
    ? matches.map((requester) => `
        <button
          class="requester-option"
          type="button"
          role="option"
          data-requester-id="${requester.id}"
          aria-selected="${requester.id === selectedSubmitForRequesterId}"
        >
          <strong>${escapeHtml(requester.name)}</strong>
          <small>${escapeHtml(requester.email)}</small>
        </button>`).join("")
    : `<p class="requester-options-empty">${requesterDirectory.length ? "No matching requester accounts." : "No requester accounts are available."}</p>`;
}

function openRequesterOptions(query = "") {
  renderRequesterOptions(query);
  setRequesterOptionsOpen(true);
}

function closeRequesterOptions() {
  setRequesterOptionsOpen(false);
}

function chooseSubmitForRequester(requester) {
  if (!requester) return;
  selectedSubmitForRequesterId = requester.id;
  const input = document.getElementById("submit-for-person");
  input.value = requesterDirectoryLabel(requester);
  input.setCustomValidity("");
  applySelectedRequesterDefaults(requester);
  closeRequesterOptions();
}

function applySelectedRequesterDefaults(requester) {
  if (!requester) return;
  if (requester.building && buildings.includes(requester.building)) {
    buildingInput.value = requester.building;
  }
  if (requester.location) locationInput.value = requester.location;
}

async function loadRequesterDirectory() {
  const input = document.getElementById("submit-for-person");
  const toggle = document.getElementById("requester-combobox-toggle");
  const help = document.getElementById("submit-for-person-help");
  input.disabled = true;
  toggle.disabled = true;
  input.placeholder = "Loading staff accounts...";
  help.textContent = "Loading requester accounts...";
  const response = await apiFetch("/api/requesters/directory/");
  requesterDirectory = response.requesters;
  selectedSubmitForRequesterId = null;
  input.value = "";
  input.disabled = false;
  toggle.disabled = false;
  input.placeholder = "Search by name or email";
  help.textContent = requesterDirectory.length
    ? "Start typing, then choose a requester account from the list."
    : "No other requester accounts are available.";
  openRequesterOptions();
}

function resetRequestForm() {
  requestForm.reset();
  populateIssueDetailOptions("");
  buildingInput.value = CURRENT_STAFF.building || "";
  locationInput.value = CURRENT_STAFF.location || "";
  fileList.innerHTML = "";
  document.getElementById("submit-for-panel").hidden = true;
  document.getElementById("submit-for-person").required = false;
  document.getElementById("submit-for-person").setCustomValidity("");
  selectedSubmitForRequesterId = null;
  closeRequesterOptions();
  document.getElementById("submit-for-toggle").textContent = "Submit for someone else";
}

async function uploadTicketAttachments(ticketId, guestToken, files) {
  if (!files.length) return [];
  const body = new FormData();
  files.forEach((file) => body.append("files", file));
  const headers = guestToken ? { "X-Guest-Token": guestToken } : {};
  const response = await apiFetch(`/api/tickets/${ticketId}/attachments/`, {
    method: "POST",
    headers,
    body,
  });
  return response.attachments.map((attachment) => ({
    id: attachment.id,
    name: attachment.name,
    size: attachment.size,
    uploadedBy: attachment.uploaded_by,
    downloadUrl: attachment.download_url,
  }));
}

async function createTicketFromForm(formData) {
  const authenticatedRequester = currentSession.authenticated && PORTAL_MODE !== "guest";
  const impact = formData.get("impact");
  const selectedSymptom = String(formData.get("symptom")).trim();
  const addedDetails = String(formData.get("details") || "").trim();
  const ticketDetails = addedDetails || `Requester selected: ${selectedSymptom}.`;
  const payload = {
    title: selectedSymptom,
    category: formData.get("category"),
    symptom: selectedSymptom,
    building: formData.get("building"),
    location: String(formData.get("location")).trim(),
    impact,
    details: ticketDetails,
    device_type: formData.get("deviceType") || "",
    asset_tag: String(formData.get("assetTag") || "").trim(),
    channel: "portal",
  };
  if (!authenticatedRequester) {
    payload.requester = {
      name: String(formData.get("guestName") || "").trim(),
      email: String(formData.get("guestEmail") || "").trim(),
    };
    CURRENT_STAFF.name = payload.requester.name;
    CURRENT_STAFF.email = payload.requester.email;
  }
  const submitForPanel = document.getElementById("submit-for-panel");
  if (authenticatedRequester && !submitForPanel.hidden) {
    const selectedRequester = validateSubmitForRequester();
    if (!selectedRequester) {
      const error = new Error("submit_for_account_required");
      error.payload = { error: "submit_for_account_required" };
      throw error;
    }
    payload.submit_for = {
      user_id: selectedRequester.id,
    };
  }
  const files = [...attachmentsInput.files];
  const response = await apiFetch("/api/tickets/", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  const ticket = normalizeTicket(response);
  const guestToken = response.guest_token || "";
  try {
    ticket.attachments = await uploadTicketAttachments(ticket.id, guestToken, files);
  } catch (error) {
    ticket.attachmentUploadFailed = true;
  }
  ticket.confirmationEmailSent = Boolean(response.email_result?.sent);
  ticket.confirmationEmailReason = response.email_result?.reason || "";
  state.tickets.unshift(ticket);
  if (!payload.submit_for) {
    CURRENT_STAFF.building = payload.building;
    CURRENT_STAFF.location = payload.location;
  }
  if (authenticatedRequester && !payload.submit_for) {
    currentSession.building = payload.building;
    currentSession.location = payload.location;
  }
  lastGuestToken = guestToken;
  if (lastGuestToken) sessionStorage.setItem("wcsd-last-guest-token", lastGuestToken);
  return ticket;
}

function ticketMatchesFilter(ticket, useAdvanced = true) {
  const isOpen = !["Resolved", "Closed"].includes(ticket.status);
  let queueMatch = isOpen;
  if (activeFilter === "unassigned") queueMatch = isOpen && ticket.assignee === "Unassigned";
  if (activeFilter === "messages") queueMatch = isOpen && ticket.unreadMessageCount > 0;
  if (activeFilter === "mine") queueMatch = isOpen && ticket.assignee === CURRENT_TECH;
  if (activeFilter === "attention") queueMatch = isOpen && ["New", "Needs Attention"].includes(ticket.status);
  if (activeFilter === "waiting") queueMatch = ticket.status.startsWith("Waiting");
  if (activeFilter === "resolved") queueMatch = ["Resolved", "Closed"].includes(ticket.status);
  if (!queueMatch || !useAdvanced) return queueMatch;
  return (!advancedFilters.priority || ticket.priority === advancedFilters.priority)
    && (!advancedFilters.building || ticket.building === advancedFilters.building)
    && (!advancedFilters.category || ticket.category === advancedFilters.category);
}

function filterLabel(filter) {
  return {
    unassigned: "Unassigned",
    messages: "New messages",
    mine: "My tickets",
    attention: "Needs attention",
    waiting: "Waiting",
    open: "All open",
    resolved: "Resolved",
  }[filter];
}

function priorityRank(priority) {
  return { P1: 1, P2: 2, P3: 3, P4: 4 }[priority] ?? 5;
}

function renderQueueCounts() {
  const count = (filter) => state.tickets.filter((ticket) => {
    const previous = activeFilter;
    activeFilter = filter;
    const matches = ticketMatchesFilter(ticket, false);
    activeFilter = previous;
    return matches;
  }).length;
  document.getElementById("count-unassigned").textContent = count("unassigned");
  document.getElementById("count-messages").textContent = count("messages");
  document.getElementById("count-mine").textContent = count("mine");
  document.getElementById("count-attention").textContent = count("attention");
  document.getElementById("count-waiting").textContent = count("waiting");
  document.getElementById("count-open").textContent = count("open");
  document.getElementById("count-resolved").textContent = count("resolved");
}

function renderTechTicketList() {
  const search = ticketSearch.value.trim().toLowerCase();
  const tickets = state.tickets
    .filter(ticketMatchesFilter)
    .filter((ticket) => {
      if (!search) return true;
      return [
        ticketNumber(ticket.id),
        ticket.title,
        ticket.requester.name,
        ticket.requester.email,
        ticket.building,
        ticket.location,
        ticket.category,
      ].some((value) => String(value).toLowerCase().includes(search));
    })
    .sort((a, b) => priorityRank(a.priority) - priorityRank(b.priority) || b.id - a.id);

  document.getElementById("queue-title").textContent = filterLabel(activeFilter);
  const list = document.getElementById("tech-ticket-list");
  list.innerHTML = tickets.length
    ? tickets
        .map(
          (ticket) => `
            <button class="tech-ticket-row ${selectedTicketId === ticket.id ? "selected" : ""}" type="button" data-tech-ticket="${ticket.id}">
              <span class="ticket-list-primary">
                <span class="ticket-list-topline"><span class="ticket-number">${ticketNumber(ticket.id)}</span><span class="priority-pill ${ticket.priority.toLowerCase()}">${ticket.priority}</span>${ticket.unreadMessageCount ? `<span class="new-message-pill">${ticket.unreadMessageCount === 1 ? "New message" : `${ticket.unreadMessageCount} new`}</span>` : ""}</span>
                <h3>${escapeHtml(ticket.title)}</h3>
                <p>${escapeHtml(ticket.requester.name)} · ${escapeHtml(ticket.building)} · ${escapeHtml(ticket.location)}</p>
              </span>
              <span class="ticket-list-side">
                <time>${escapeHtml(ticket.updated)}</time>
                <span class="status-pill ${statusClass(ticket.status)}">${escapeHtml(ticket.status)}</span>
              </span>
            </button>`,
        )
        .join("")
    : '<div class="empty-queue">No tickets match this queue.</div>';

  list.querySelectorAll("[data-tech-ticket]").forEach((button) => {
    button.addEventListener("click", async () => {
      selectedTicketId = Number(button.dataset.techTicket);
      await loadTicketDetail(selectedTicketId);
      renderQueueCounts();
      renderTechTicketList();
      renderTechTicketDetail(selectedTicketId);
      if (window.innerWidth < 801) document.getElementById("tech-ticket-panel").scrollIntoView({ behavior: "smooth" });
    });
  });
}

function optionMarkup(options, selected) {
  const available = [...options];
  if (selected && !available.includes(selected)) available.unshift(selected);
  return available.map((option) => `<option ${option === selected ? "selected" : ""}>${escapeHtml(option)}</option>`).join("");
}

function assigneeMarkup(ticket) {
  const choices = [...technicians];
  if (ticket.assignee !== "Unassigned" && !choices.some((tech) => tech.email === ticket.assigneeEmail)) {
    choices.unshift({ name: ticket.assignee, email: ticket.assigneeEmail || ticket.assignee });
  }
  return `<option value="" ${ticket.assignee === "Unassigned" ? "selected" : ""}>Unassigned</option>${choices
    .map((tech) => `<option value="${escapeHtml(tech.email)}" ${tech.email === ticket.assigneeEmail ? "selected" : ""}>${escapeHtml(tech.name)}</option>`)
    .join("")}`;
}

function renderTechTicketDetail(ticketId) {
  const ticket = state.tickets.find((item) => item.id === Number(ticketId));
  const empty = document.getElementById("tech-empty-state");
  const detail = document.getElementById("tech-ticket-detail");
  if (!ticket) {
    empty.hidden = false;
    detail.hidden = true;
    return;
  }

  empty.hidden = true;
  detail.hidden = false;
  detail.innerHTML = `
    <header class="tech-detail-header">
      <div class="tech-detail-topline">
        <div class="ticket-meta-row"><span class="ticket-number">${ticketNumber(ticket.id)}</span><span class="priority-pill ${ticket.priority.toLowerCase()}">${ticket.priority}</span><span class="status-pill ${statusClass(ticket.status)}">${escapeHtml(ticket.status)}</span></div>
        <span class="channel-pill">${escapeHtml(ticket.channel)}</span>
      </div>
      <h2>${escapeHtml(ticket.title)}</h2>
      <div class="ticket-meta-row"><span class="meta-text">${escapeHtml(ticket.requester.name)}</span><span class="meta-text">${escapeHtml(ticket.building)} · ${escapeHtml(ticket.location)}</span><span class="meta-text">Updated ${escapeHtml(ticket.updated)}</span></div>
    </header>
    <div class="tech-detail-layout">
      <div class="tech-conversation-column">
        <div class="conversation">${renderMessages(ticket, true)}</div>
        <div class="composer ${composerMode === "internal" ? "internal-mode" : ""}" id="tech-composer">
          <div class="composer-tabs">
            <button class="composer-tab ${composerMode === "public" ? "active" : ""}" type="button" data-composer-mode="public">Reply to requester <span class="email-chip">Email</span></button>
            <button class="composer-tab ${composerMode === "internal" ? "active" : ""}" type="button" data-composer-mode="internal">Internal note</button>
          </div>
          <textarea id="tech-reply-text" aria-label="${composerMode === "internal" ? "Internal note" : "Reply to requester"}" placeholder="${composerMode === "internal" ? "Add a note visible only to technicians…" : ""}"></textarea>
          ${composerMode === "internal" ? '<p class="composer-delivery internal-delivery">Visible only to technicians. No email will be sent.</p>' : ""}
          <div class="composer-actions">
            <div>
              ${
                composerMode === "internal"
                  ? '<button class="primary-button" type="button" data-tech-action="note">Add note</button>'
                  : '<button class="primary-button" type="button" data-tech-action="send">Send email</button>'
              }
            </div>
          </div>
        </div>
      </div>
      <aside class="tech-properties">
        <div class="property-group"><label for="detail-status">Status</label><select id="detail-status">${optionMarkup(statuses, ticket.status)}</select></div>
        <div class="property-group"><label for="detail-assignee">Assigned to</label><select id="detail-assignee">${assigneeMarkup(ticket)}</select></div>
        <div class="property-group"><label for="detail-category">Category</label><select id="detail-category">${optionMarkup(categories, ticket.category)}</select></div>
        <div class="property-group"><span class="property-label">Requester</span><div class="property-value"><strong>${escapeHtml(ticket.requester.name)}</strong><small>${escapeHtml(ticket.requester.email)}</small></div></div>
        <div class="property-group"><span class="property-label">Location</span><div class="property-value"><strong>${escapeHtml(ticket.building)}</strong><small>${escapeHtml(ticket.location)}</small></div></div>
        <div class="property-group"><span class="property-label">Impact</span><div class="property-value">${escapeHtml(ticket.impact)}</div></div>
        <div class="property-group"><span class="property-label">Device</span><div class="property-value">${escapeHtml(ticket.deviceType || "Not provided")}${ticket.assetTag ? `<small>${escapeHtml(ticket.assetTag)}</small>` : ""}</div></div>
        <div class="property-group"><span class="property-label">Attachments</span><div class="property-value attachment-list">${renderAttachments(ticket)}</div></div>
      </aside>
    </div>`;

  detail.querySelectorAll("[data-composer-mode]").forEach((button) => {
    button.addEventListener("click", () => {
      composerMode = button.dataset.composerMode;
      renderTechTicketDetail(ticket.id);
      document.getElementById("tech-reply-text")?.focus();
    });
  });

  document.getElementById("detail-status").addEventListener("change", (event) => {
    const nextStatus = event.target.value;
    if (nextStatus === "Resolved" && !window.confirm(`Resolve ${ticketNumber(ticket.id)}? The requester will be emailed automatically.`)) {
      event.target.value = ticket.status;
      return;
    }
    updateTicketProperty(ticket, "status", nextStatus).catch((error) => showToast(readableError(error)));
  });
  document.getElementById("detail-assignee").addEventListener("change", (event) => updateTicketProperty(ticket, "assignee", event.target.value).catch((error) => showToast(readableError(error))));
  document.getElementById("detail-category").addEventListener("change", (event) => updateTicketProperty(ticket, "category", event.target.value).catch((error) => showToast(readableError(error))));

  detail.querySelectorAll("[data-tech-action]").forEach((button) => {
    button.addEventListener("click", () => sendTechMessage(ticket, button.dataset.techAction).catch((error) => showToast(readableError(error))));
  });

}

async function updateTicketProperty(ticket, property, value) {
  const statusKeys = {
    New: "new",
    "Needs Attention": "needs_attention",
    "In Progress": "in_progress",
    "Waiting on Requester": "waiting_requester",
    "Waiting on Vendor": "waiting_vendor",
    Resolved: "resolved",
    Closed: "closed",
  };
  const payload = property === "status"
    ? { status: statusKeys[value] }
    : property === "assignee"
      ? { assignee_email: value }
      : { [property]: value };
  const response = await apiFetch(`/api/tickets/${ticket.id}/`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
  const updated = normalizeTicket(response);
  state.tickets[state.tickets.findIndex((item) => item.id === ticket.id)] = updated;
  renderQueueCounts();
  renderTechTicketList();
  renderStaffNavigation();
  renderTechTicketDetail(ticket.id);
  const label = property[0].toUpperCase() + property.slice(1);
  if (response.notification_result?.sent) {
    showToast(`${label} updated and the requester was emailed.`);
  } else if (response.notification_result?.reason === "delivery_failed") {
    showToast(`${label} updated, but Gmail delivery failed.`);
  } else if (response.notification_result) {
    showToast(`${label} updated. Email is not configured.`);
  } else {
    showToast(`${label} updated.`);
  }
}

async function sendTechMessage(ticket, action) {
  const textarea = document.getElementById("tech-reply-text");
  const body = textarea.value.trim();
  if (!body) {
    textarea.focus();
    showToast("Write a reply or note first.");
    return;
  }

  const internal = composerMode === "internal" || action === "note";
  const sentMessage = await apiFetch(`/api/tickets/${ticket.id}/messages/`, {
    method: "POST",
    body: JSON.stringify({ body, visibility: internal ? "internal" : "public" }),
  });
  const updated = await loadTicketDetail(ticket.id);
  renderQueueCounts();
  renderTechTicketList();
  renderStaffNavigation();
  renderTechTicketDetail(updated.id);
  if (internal) {
    showToast("Internal note added.");
  } else if (sentMessage.email_result?.sent) {
    showToast(`Reply emailed. Ticket is ${updated.status} and assigned to ${updated.assignee}.`);
  } else if (sentMessage.email_result?.reason === "delivery_failed") {
    showToast("Reply saved, but Gmail delivery failed. Check Administration for configuration.");
  } else {
    showToast("Reply saved. Gmail is not configured yet.");
  }
}

function renderTechWorkspace() {
  renderQueueCounts();
  document.querySelectorAll(".queue-button").forEach((button) => button.classList.toggle("active", button.dataset.filter === activeFilter));
  renderTechTicketList();
  renderTechTicketDetail(selectedTicketId);
}

function populateTechNewTicketControls() {
  const category = document.getElementById("tech-ticket-category");
  const building = document.getElementById("tech-ticket-building");
  const selectedCategory = category.value;
  const selectedBuilding = building.value;
  category.innerHTML = `<option value="">Choose an issue type</option>${categories.map((option) => `<option value="${escapeHtml(option)}">${escapeHtml(option)}</option>`).join("")}`;
  building.innerHTML = `<option value="">Choose a building</option>${buildings.map((option) => `<option value="${escapeHtml(option)}">${escapeHtml(option)}</option>`).join("")}`;
  if (categories.includes(selectedCategory)) category.value = selectedCategory;
  if (buildings.includes(selectedBuilding)) building.value = selectedBuilding;
  populateTechIssueDetailOptions(category.value);
}

function populateTechIssueDetailOptions(category) {
  const detail = document.getElementById("tech-ticket-detail");
  const options = symptomOptions[category] || [];
  detail.innerHTML = options.length
    ? `<option value="">Choose an issue detail</option>${options.map((option) => `<option value="${escapeHtml(option)}">${escapeHtml(option)}</option>`).join("")}`
    : '<option value="">Choose an issue type first</option>';
  detail.disabled = options.length === 0;
}

function populateAdvancedFilterControls() {
  const buildingFilter = document.getElementById("filter-building");
  const categoryFilter = document.getElementById("filter-category");
  buildingFilter.innerHTML = `<option value="">All buildings</option>${buildings.map((option) => `<option value="${escapeHtml(option)}">${escapeHtml(option)}</option>`).join("")}`;
  categoryFilter.innerHTML = `<option value="">All issue types</option>${categories.map((option) => `<option value="${escapeHtml(option)}">${escapeHtml(option)}</option>`).join("")}`;
  buildingFilter.value = advancedFilters.building;
  categoryFilter.value = advancedFilters.category;
}

function populateLookupControls() {
  const selectedCategory = categoryInput.value;
  const selectedBuilding = buildingInput.value;
  categoryInput.innerHTML = `<option value="">Choose an issue type</option>${categories.map((option) => `<option value="${escapeHtml(option)}">${escapeHtml(option)}</option>`).join("")}`;
  buildingInput.innerHTML = `<option value="">Choose a building</option>${buildings.map((option) => `<option value="${escapeHtml(option)}">${escapeHtml(option)}</option>`).join("")}`;
  if (categories.includes(selectedCategory)) categoryInput.value = selectedCategory;
  if (buildings.includes(selectedBuilding)) buildingInput.value = selectedBuilding;
  populateIssueDetailOptions(categoryInput.value);
}

async function loadRequestFormLookups() {
  const payload = await apiFetch("/api/lookups/");
  buildings = payload.buildings.map((building) => building.name);
  categories = payload.issue_types.map((issueType) => issueType.name);
  symptomOptions = Object.fromEntries(
    payload.issue_types.map((issueType) => [issueType.name, issueType.details.map((detail) => detail.name)]),
  );
  deviceOptions = Object.fromEntries(
    payload.issue_types.map((issueType) => [issueType.name, issueType.device_options.map((device) => device.name)]),
  );
  issueTypeRequiresDevice = Object.fromEntries(
    payload.issue_types.map((issueType) => [issueType.name, issueType.requires_device]),
  );
  populateLookupControls();
  populateTechNewTicketControls();
  populateAdvancedFilterControls();
}

function populateIssueDetailOptions(category) {
  const options = symptomOptions[category] || [];
  symptomInput.innerHTML = options.length
    ? `<option value="">Choose an issue detail</option>${options.map((option) => `<option>${escapeHtml(option)}</option>`).join("")}`
    : '<option value="">Choose an issue type first</option>';
  symptomInput.disabled = options.length === 0;

  const needsDevice = Boolean(issueTypeRequiresDevice[category]);
  const availableDevices = deviceOptions[category] || [];
  const choices = availableDevices.length ? availableDevices : ["Other device"];
  deviceTypeInput.innerHTML = needsDevice
    ? `<option value="">Choose a device</option>${choices.map((option) => `<option>${escapeHtml(option)}</option>`).join("")}`
    : "";
  deviceFields.hidden = !needsDevice;
  deviceTypeInput.required = needsDevice;
}

function readableError(error) {
  const code = error?.payload?.error;
  if (code === "invalid_credentials") return "The email/username or password is incorrect.";
  if (code === "account_exists") return "An account already exists for that email.";
  if (code === "account_domain_required") return `Requester accounts require an @${error.payload.domain} address.`;
  if (code === "authentication_required") return "Sign in with your staff account to continue.";
  if (code === "verification_email_failed") return "We could not send the verification code. Check the help desk Gmail configuration and try again.";
  if (code === "verification_code_recently_sent") return "A code was just sent. Wait one minute before requesting another.";
  if (code === "verification_rate_limited") return "Too many verification codes were requested. Try again in about an hour.";
  if (code === "verification_code_required") return "Enter the six-digit code from your email.";
  if (code === "verification_invalid") return `That code is not valid.${error.payload.attempts_remaining !== undefined ? ` ${error.payload.attempts_remaining} attempt(s) remaining.` : ""}`;
  if (code === "verification_expired") return "That code expired. Start account creation again for a new one.";
  if (code === "verification_locked") return "Too many incorrect codes were entered. Start account creation again.";
  if (code === "weak_password") return (error.payload.messages || ["Choose a stronger password."]).join(" ");
  if (code === "guest_name_email_required") return "Enter your name and email before submitting.";
  if (code === "guest_rate_limited") return "Too many guest requests were submitted from this address. Try again later or contact the main office.";
  if (code === "submit_for_name_email_required") return "Enter the staff member's name and email.";
  if (code === "submit_for_staff_domain_required") return `Submit-on-behalf requests require an @${error.payload.domain} staff address.`;
  if (code === "submit_for_permission_required") return "Your account does not have permission to submit requests for someone else.";
  if (code === "submit_for_account_required") return "Choose a requester account from the list.";
  if (code === "invalid_email") return "Enter a valid email address.";
  if (code === "invalid_issue_type") return "Choose an active issue type.";
  if (code === "invalid_issue_detail") return "Choose an issue detail for that issue type.";
  if (code === "invalid_building") return "Choose an active building.";
  if (code === "technician_required") return "A technician account is required.";
  if (code === "report_access_denied") return "Your account does not have permission to view reports.";
  if (code === "invalid_report_date") return "Choose valid report start and end dates.";
  if (code === "invalid_assignee") return "Choose an active technician account.";
  if (code === "attachment_too_large") return "Each attachment must be 20 MB or smaller.";
  if (code === "attachment_type_not_allowed") return "That file type is not allowed. Use an image, PDF, Office file, text, CSV, or log file.";
  if (code === "too_many_attachments") return "Attach no more than five files at a time.";
  if (code === "alert_title_message_required") return "Add both a headline and service details.";
  if (code === "invalid_alert_end_time") return "Choose a valid time for the banner to end.";
  return "Something went wrong. Please try again.";
}

function showFormError(elementId, error) {
  const element = document.getElementById(elementId);
  element.textContent = readableError(error);
  element.hidden = false;
}

function openAccountModal(mode = "login") {
  const modal = document.getElementById("account-modal");
  const loginForm = document.getElementById("requester-login-form");
  const registerForm = document.getElementById("requester-register-form");
  const verificationForm = document.getElementById("requester-verification-form");
  const registering = mode === "register";
  modal.hidden = false;
  loginForm.hidden = registering;
  registerForm.hidden = !registering;
  verificationForm.hidden = true;
  document.getElementById("account-modal-title").textContent = registering ? "Create an account" : "Sign in";
  document.getElementById("account-modal-description").textContent = registering
    ? "Create a requester account to see all of your tickets in one place."
    : "Sign in to see your requests from any device.";
  document.getElementById(registering ? "register-name" : "requester-login-email").focus();
}

function closeAccountModal() {
  document.getElementById("account-modal").hidden = true;
  document.querySelectorAll("#account-modal .form-error").forEach((error) => {
    error.hidden = true;
    error.textContent = "";
  });
}

async function completeRequesterSignIn(session) {
  currentSession = session;
  document.getElementById("requester-login-form").reset();
  document.getElementById("requester-register-form").reset();
  document.getElementById("requester-verification-form").reset();
  applySessionToUi();
  closeAccountModal();
  showStaffPage("tickets");
  try {
    await loadTickets();
    renderStaffNavigation();
    await openLinkedTicket();
  } catch (error) {
    showToast("You are signed in, but the ticket list could not be refreshed. Try the refresh button.");
  }
}

async function initializePortal() {
  currentSession = PORTAL_MODE === "guest"
    ? { authenticated: false, role: "guest", name: "Guest requester", email: "" }
    : await apiFetch("/api/auth/session/");
  try {
    await loadRequestFormLookups();
  } catch (error) {
    console.warn("Could not load request form choices; using built-in defaults", error);
    populateLookupControls();
  }
  applySessionToUi();
  try {
    await loadAlerts();
  } catch (error) {
    console.warn("Could not load service alerts", error);
  }
  if (PORTAL_MODE === "tech") {
    if (REPORT_ROLES.includes(currentSession.role)) {
      try {
        if (TECHNICIAN_ROLES.includes(currentSession.role)) {
          await Promise.all([loadTickets(), loadTechnicians()]);
        }
      } catch (error) {
        showToast("Signed in, but tickets could not be refreshed.");
      }
      setRole("tech");
      if (currentSession.role === "report_viewer") await openReportsModal();
      else await openLinkedTechnicianTicket();
    }
    return;
  }
  if (currentSession.authenticated) {
    try {
      await loadTickets();
    } catch (error) {
      showToast("Signed in, but tickets could not be refreshed.");
    }
  }
  setRole("staff");
  await openLinkedTicket();
}

async function openLinkedTechnicianTicket() {
  if (PORTAL_MODE !== "tech" || !currentSession.authenticated) return false;
  const target = linkedTicketTarget();
  if (!target) return false;
  try {
    selectedTicketId = target.ticketId;
    await loadTicketDetail(target.ticketId);
    renderTechWorkspace();
    return true;
  } catch (error) {
    showToast("The linked ticket could not be opened.");
    return false;
  }
}

async function refreshTechnicianWorkspaceQuietly() {
  if (
    PORTAL_MODE !== "tech"
    || !TECHNICIAN_ROLES.includes(currentSession.role)
    || document.visibilityState !== "visible"
  ) return;

  const detailPanel = document.getElementById("tech-ticket-detail");
  const userIsEditing = detailPanel?.contains(document.activeElement)
    || Boolean(document.getElementById("tech-reply-text")?.value.trim());
  const previousUnread = new Map(
    state.tickets.map((ticket) => [ticket.id, ticket.unreadMessageCount]),
  );
  await loadTickets();
  const newMessages = state.tickets.filter(
    (ticket) => ticket.unreadMessageCount > (previousUnread.get(ticket.id) ?? ticket.unreadMessageCount),
  );
  renderQueueCounts();
  renderTechTicketList();
  if (newMessages.length === 1) {
    showToast(`New message on ${ticketNumber(newMessages[0].id)}.`);
  } else if (newMessages.length > 1) {
    showToast(`New messages on ${newMessages.length} tickets.`);
  }
  if (selectedTicketId && !userIsEditing) {
    await loadTicketDetail(selectedTicketId);
    renderQueueCounts();
    renderTechTicketList();
    renderTechTicketDetail(selectedTicketId);
  }
}

document.querySelectorAll("[data-role]").forEach((button) => {
  button.addEventListener("click", () => setRole(button.dataset.role));
});

const previewLabel = document.querySelector(".preview-label");
if (PORTAL_MODE === "tech") {
  document.title = "WCSD IT Help Desk — Technician";
  previewLabel.textContent = "Technician portal";
} else if (PORTAL_MODE === "guest") {
  document.title = "WCSD Guest IT Support";
  previewLabel.textContent = "Guest portal";
  document.querySelector(".welcome-block h1").textContent = "Submit a guest request";
  document.querySelector(".welcome-block > p:last-child").textContent = "Use this form only when a staff account is not available.";
  document.querySelector("#guest-intake .eyebrow").textContent = "Guest contact";
} else {
  document.title = "WCSD IT Help Desk";
  previewLabel.textContent = "Staff portal";
}

document.querySelectorAll("[data-staff-page]").forEach((button) => {
  button.addEventListener("click", (event) => {
    event.preventDefault();
    showStaffPage(button.dataset.staffPage);
  });
});

categoryInput.addEventListener("change", () => {
  populateIssueDetailOptions(categoryInput.value);
});

attachmentsInput.addEventListener("change", () => {
  fileList.innerHTML = [...attachmentsInput.files].map((file) => `<span class="file-pill">${escapeHtml(file.name)}</span>`).join("");
});

requestForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!requestForm.reportValidity()) return;
  const submitButton = requestForm.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  submitButton.textContent = "Submitting…";
  try {
    const ticket = await createTicketFromForm(new FormData(requestForm));
    lastSubmittedTicketId = ticket.id;
    selectedTicketId = ticket.id;
    document.getElementById("confirmation-number").textContent = ticketNumber(ticket.id);
    document.getElementById("confirmation-message").textContent = "A technician will be in touch shortly.";
    const confirmationRecipient = ticket.requester.email;
    document.getElementById("confirmation-email-note").textContent = ticket.confirmationEmailSent
      ? `We emailed the ticket details and a secure link to ${confirmationRecipient}.`
      : "Your request was saved, but the confirmation email could not be sent. You can still view the request now.";
    if (ticket.attachmentUploadFailed) {
      document.getElementById("confirmation-email-note").textContent += " One or more attachments could not be uploaded.";
    }
    resetRequestForm();
    renderStaffNavigation();
    showStaffPage("confirmation");
  } catch (error) {
    showToast(readableError(error));
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = "Submit support request";
  }
});

document.getElementById("view-submitted-ticket").addEventListener("click", async () => {
  if (!lastSubmittedTicketId) return;
  try {
    await loadTicketDetail(lastSubmittedTicketId, lastGuestToken);
    showStaffPage("detail", lastSubmittedTicketId);
  } catch (error) {
    showToast(readableError(error));
  }
});

document.getElementById("staff-sign-in").addEventListener("click", () => openAccountModal("login"));
document.getElementById("staff-create-account").addEventListener("click", () => {
  document.getElementById("register-name").value = document.getElementById("guest-name").value;
  document.getElementById("register-email").value = document.getElementById("guest-email").value;
  openAccountModal("register");
});
document.getElementById("gate-sign-in").addEventListener("click", () => openAccountModal("login"));
document.getElementById("gate-create-account").addEventListener("click", () => openAccountModal("register"));
document.getElementById("submit-for-person").addEventListener("input", (event) => {
  selectedSubmitForRequesterId = null;
  validateSubmitForRequester();
  openRequesterOptions(event.currentTarget.value);
});
document.getElementById("submit-for-person").addEventListener("focus", () => {
  openRequesterOptions();
});
document.getElementById("submit-for-person").addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    closeRequesterOptions();
    return;
  }
  if (event.key === "ArrowDown") {
    event.preventDefault();
    openRequesterOptions(event.currentTarget.value);
    document.querySelector(".requester-option")?.focus();
    return;
  }
  if (event.key === "Enter" && !document.getElementById("submit-for-options").hidden) {
    const firstOption = document.querySelector(".requester-option");
    if (firstOption) {
      event.preventDefault();
      firstOption.click();
    }
  }
});
document.getElementById("requester-combobox-toggle").addEventListener("click", () => {
  const options = document.getElementById("submit-for-options");
  if (options.hidden) {
    openRequesterOptions();
    document.getElementById("submit-for-person").focus();
  } else {
    closeRequesterOptions();
  }
});
document.getElementById("submit-for-options").addEventListener("click", (event) => {
  const option = event.target.closest("[data-requester-id]");
  if (!option) return;
  const requester = requesterDirectory.find((item) => item.id === Number(option.dataset.requesterId));
  chooseSubmitForRequester(requester);
});
document.getElementById("submit-for-options").addEventListener("keydown", (event) => {
  const options = [...document.querySelectorAll(".requester-option")];
  const currentIndex = options.indexOf(document.activeElement);
  if (event.key === "ArrowDown") {
    event.preventDefault();
    options[Math.min(options.length - 1, currentIndex + 1)]?.focus();
  }
  if (event.key === "ArrowUp") {
    event.preventDefault();
    if (currentIndex <= 0) document.getElementById("submit-for-person").focus();
    else options[currentIndex - 1]?.focus();
  }
  if (event.key === "Escape") {
    closeRequesterOptions();
    document.getElementById("submit-for-person").focus();
  }
});
document.addEventListener("click", (event) => {
  if (!document.getElementById("requester-combobox").contains(event.target)) {
    closeRequesterOptions();
  }
});
document.getElementById("submit-for-toggle").addEventListener("click", async (event) => {
  const panel = document.getElementById("submit-for-panel");
  panel.hidden = !panel.hidden;
  const personInput = document.getElementById("submit-for-person");
  personInput.required = !panel.hidden;
  event.currentTarget.textContent = panel.hidden ? "Submit for someone else" : "Submit as myself";
  if (panel.hidden) {
    personInput.value = "";
    personInput.setCustomValidity("");
    selectedSubmitForRequesterId = null;
    closeRequesterOptions();
    buildingInput.value = CURRENT_STAFF.building || "";
    locationInput.value = CURRENT_STAFF.location || "";
    return;
  }
  try {
    await loadRequesterDirectory();
    personInput.focus();
  } catch (error) {
    personInput.disabled = false;
    document.getElementById("requester-combobox-toggle").disabled = false;
    personInput.placeholder = "Could not load staff accounts";
    showToast(readableError(error));
  }
});
document.getElementById("account-modal-close").addEventListener("click", closeAccountModal);
document.getElementById("account-modal").addEventListener("click", (event) => {
  if (event.target.id === "account-modal") closeAccountModal();
});
document.getElementById("show-register").addEventListener("click", () => openAccountModal("register"));
document.getElementById("show-login").addEventListener("click", () => openAccountModal("login"));

document.getElementById("requester-login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  document.getElementById("requester-login-error").hidden = true;
  try {
    const session = await apiFetch("/api/auth/login/", {
      method: "POST",
      body: JSON.stringify({
        login: document.getElementById("requester-login-email").value.trim(),
        password: document.getElementById("requester-login-password").value,
        remember: document.getElementById("requester-remember").checked,
      }),
    });
    await completeRequesterSignIn(session);
  } catch (error) {
    showFormError("requester-login-error", error);
  }
});

document.getElementById("requester-register-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  document.getElementById("requester-register-error").hidden = true;
  try {
    const verification = await apiFetch("/api/auth/register/", {
      method: "POST",
      body: JSON.stringify({
        name: document.getElementById("register-name").value.trim(),
        email: document.getElementById("register-email").value.trim(),
        password: document.getElementById("register-password").value,
      }),
    });
    document.getElementById("requester-register-form").hidden = true;
    document.getElementById("requester-login-form").hidden = true;
    document.getElementById("requester-verification-form").hidden = false;
    document.getElementById("verification-challenge-id").value = verification.challenge_id;
    document.getElementById("verification-email").textContent = verification.email;
    document.getElementById("account-modal-title").textContent = "Check your email";
    document.getElementById("account-modal-description").textContent = "Enter the code to finish creating your requester account.";
    document.getElementById("verification-code").focus();
    showToast("Verification code sent.");
  } catch (error) {
    showFormError("requester-register-error", error);
  }
});

document.getElementById("requester-verification-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  document.getElementById("requester-verification-error").hidden = true;
  const submitButton = event.currentTarget.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  submitButton.textContent = "Verifying...";
  try {
    const session = await apiFetch("/api/auth/register/verify/", {
      method: "POST",
      body: JSON.stringify({
        challenge_id: document.getElementById("verification-challenge-id").value,
        code: document.getElementById("verification-code").value.trim(),
      }),
    });
    await completeRequesterSignIn(session);
    showToast("Your requester account is ready.");
  } catch (error) {
    showFormError("requester-verification-error", error);
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = "Verify and create account";
  }
});

document.getElementById("restart-registration").addEventListener("click", () => {
  document.getElementById("requester-verification-form").reset();
  openAccountModal("register");
});

document.getElementById("staff-logout").addEventListener("click", async () => {
  currentSession = await apiFetch("/api/auth/logout/", { method: "POST" });
  state.tickets = [];
  selectedTicketId = null;
  applySessionToUi();
  renderStaffNavigation();
  showStaffPage("new");
});

document.getElementById("tech-login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const loginForm = event.currentTarget;
  document.getElementById("tech-login-error").hidden = true;
  let session;
  try {
    session = await apiFetch("/api/auth/login/", {
      method: "POST",
      body: JSON.stringify({
        login: document.getElementById("tech-login-email").value.trim(),
        password: document.getElementById("tech-login-password").value,
        remember: false,
      }),
    });
    if (!REPORT_ROLES.includes(session.role)) {
      await apiFetch("/api/auth/logout/", { method: "POST" });
      const error = new Error("technician_required");
      error.payload = { error: "technician_required" };
      throw error;
    }
  } catch (error) {
    currentSession = { authenticated: false, role: "guest", name: "Guest requester", email: "" };
    applySessionToUi();
    showFormError("tech-login-error", error);
    return;
  }

  loginForm.reset();
  currentSession = session;
  applySessionToUi();
  setRole("tech");
  try {
    if (TECHNICIAN_ROLES.includes(currentSession.role)) {
      await Promise.all([loadTickets(), loadAlerts(), loadTechnicians()]);
      renderTechWorkspace();
      await openLinkedTechnicianTicket();
    } else {
      await openReportsModal();
    }
  } catch (error) {
    showToast("You are signed in, but the technician workspace could not be fully refreshed.");
  }
});

document.getElementById("tech-logout").addEventListener("click", async () => {
  currentSession = await apiFetch("/api/auth/logout/", { method: "POST" });
  document.getElementById("tech-login-form").reset();
  state.tickets = [];
  selectedTicketId = null;
  document.getElementById("reports-modal").hidden = true;
  applySessionToUi();
});

document.getElementById("admin-link").addEventListener("click", () => {
  window.location.href = "/admin/";
});

function openTechNewTicketModal() {
  populateTechNewTicketControls();
  document.getElementById("tech-new-ticket-error").hidden = true;
  document.getElementById("tech-new-ticket-modal").hidden = false;
  document.getElementById("tech-requester-name").focus();
}

function closeTechNewTicketModal() {
  document.getElementById("tech-new-ticket-modal").hidden = true;
}

document.getElementById("tech-new-ticket").addEventListener("click", openTechNewTicketModal);
document.getElementById("tech-new-ticket-close").addEventListener("click", closeTechNewTicketModal);
document.getElementById("tech-new-ticket-modal").addEventListener("click", (event) => {
  if (event.target.id === "tech-new-ticket-modal") closeTechNewTicketModal();
});
document.getElementById("tech-ticket-category").addEventListener("change", (event) => {
  populateTechIssueDetailOptions(event.currentTarget.value);
});
document.getElementById("tech-ticket-files").addEventListener("change", (event) => {
  document.getElementById("tech-ticket-file-list").innerHTML = [...event.currentTarget.files]
    .map((file) => `<span class="file-pill">${escapeHtml(file.name)}</span>`)
    .join("");
});
document.getElementById("tech-new-ticket-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  if (!form.reportValidity()) return;
  const submitButton = form.querySelector('button[type="submit"]');
  submitButton.disabled = true;
  submitButton.textContent = "Creating...";
  document.getElementById("tech-new-ticket-error").hidden = true;
  try {
    const issueDetail = document.getElementById("tech-ticket-detail").value;
    const payload = {
      title: issueDetail,
      category: document.getElementById("tech-ticket-category").value,
      symptom: issueDetail,
      building: document.getElementById("tech-ticket-building").value,
      location: document.getElementById("tech-ticket-location").value.trim(),
      impact: document.getElementById("tech-ticket-impact").value,
      details: document.getElementById("tech-ticket-details").value.trim() || `Requester selected: ${issueDetail}.`,
      submit_for: {
        name: document.getElementById("tech-requester-name").value.trim(),
        email: document.getElementById("tech-requester-email").value.trim(),
      },
    };
    const response = await apiFetch("/api/tickets/", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const files = [...document.getElementById("tech-ticket-files").files];
    if (files.length) await uploadTicketAttachments(response.id, response.guest_token || "", files);
    form.reset();
    document.getElementById("tech-ticket-file-list").innerHTML = "";
    closeTechNewTicketModal();
    await loadTickets();
    selectedTicketId = response.id;
    await loadTicketDetail(response.id);
    renderTechWorkspace();
    showToast(response.email_result?.sent ? "Ticket created and the requester was emailed." : "Ticket created. Requester email was not sent.");
  } catch (error) {
    showFormError("tech-new-ticket-error", error);
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = "Create ticket";
  }
});

function localDateValue(value) {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function resetReportDates() {
  const end = new Date();
  const start = new Date();
  start.setDate(start.getDate() - 29);
  document.getElementById("report-start").value = localDateValue(start);
  document.getElementById("report-end").value = localDateValue(end);
}

function reportQueryString() {
  const parameters = new URLSearchParams();
  ["start", "end", "building", "category", "technician"].forEach((field) => {
    const value = document.getElementById(`report-${field}`).value;
    if (value) parameters.set(field, value);
  });
  return parameters.toString();
}

function populateReportFilters(options) {
  const controls = [
    ["report-building", "All buildings", options.buildings.map((name) => ({ name, value: name }))],
    ["report-category", "All issue types", options.categories.map((name) => ({ name, value: name }))],
    ["report-technician", "All technicians", [
      { name: "Unassigned", value: "unassigned" },
      ...options.technicians.map((technician) => ({ name: technician.name, value: technician.email })),
    ]],
  ];
  controls.forEach(([id, placeholder, values]) => {
    const select = document.getElementById(id);
    const selected = select.value;
    select.innerHTML = `<option value="">${escapeHtml(placeholder)}</option>${values.map((item) => `<option value="${escapeHtml(item.value)}">${escapeHtml(item.name)}</option>`).join("")}`;
    if ([...select.options].some((option) => option.value === selected)) select.value = selected;
  });
}

function reportTable(title, items) {
  const rows = items.length
    ? items.map((item) => `<tr><td>${escapeHtml(item.label)}</td><td>${item.count}</td></tr>`).join("")
    : '<tr><td colspan="2">No tickets in this period</td></tr>';
  return `<section><h3>${escapeHtml(title)}</h3><table><thead><tr><th>${escapeHtml(title)}</th><th>Tickets</th></tr></thead><tbody>${rows}</tbody></table></section>`;
}

function renderReports(report) {
  const maximumDaily = Math.max(1, ...report.daily.map((item) => item.count));
  const dailyRows = report.daily.length
    ? report.daily.map((item) => `<div class="report-day-row"><time>${escapeHtml(item.date)}</time><span><i style="width:${Math.max(4, (item.count / maximumDaily) * 100)}%"></i></span><strong>${item.count}</strong></div>`).join("")
    : '<p class="empty-report">No tickets were created during this period.</p>';
  document.getElementById("reports-content").innerHTML = `
    <div class="report-cards">
      <article><strong>${report.metrics.total}</strong><span>Total</span></article>
      <article><strong>${report.metrics.open}</strong><span>Open</span></article>
      <article><strong>${report.metrics.unassigned}</strong><span>Unassigned</span></article>
      <article><strong>${report.metrics.needs_attention}</strong><span>Need attention</span></article>
      <article><strong>${report.metrics.resolved}</strong><span>Resolved / closed</span></article>
    </div>
    <section class="report-trend"><h3>Tickets created by day</h3>${dailyRows}</section>
    <div class="report-tables">
      ${reportTable("Status", report.breakdowns.status)}
      ${reportTable("Issue type", report.breakdowns.category)}
      ${reportTable("Building", report.breakdowns.building)}
      ${reportTable("Priority", report.breakdowns.priority)}
      ${reportTable("Assigned technician", report.breakdowns.technician)}
      ${reportTable("Submission channel", report.breakdowns.channel)}
    </div>`;
}

async function loadReports() {
  const content = document.getElementById("reports-content");
  const errorElement = document.getElementById("reports-error");
  errorElement.hidden = true;
  content.innerHTML = '<div class="empty-report">Loading report...</div>';
  const query = reportQueryString();
  try {
    const report = await apiFetch(`/api/reports/summary/${query ? `?${query}` : ""}`);
    populateReportFilters(report.filter_options);
    renderReports(report);
    document.getElementById("report-export").href = `/api/reports/export.csv${query ? `?${query}` : ""}`;
  } catch (error) {
    showFormError("reports-error", error);
    content.innerHTML = "";
  }
}

async function openReportsModal() {
  const modal = document.getElementById("reports-modal");
  modal.hidden = false;
  if (!document.getElementById("report-start").value) resetReportDates();
  await loadReports();
}

function closeReportsModal() {
  if (currentSession.role === "report_viewer") return;
  document.getElementById("reports-modal").hidden = true;
}

document.getElementById("reports-link").addEventListener("click", () => {
  openReportsModal().catch((error) => showToast(readableError(error)));
});
document.getElementById("reports-modal-close").addEventListener("click", closeReportsModal);
document.getElementById("reports-modal").addEventListener("click", (event) => {
  if (event.target.id === "reports-modal") closeReportsModal();
});
document.getElementById("reports-filter-form").addEventListener("submit", (event) => {
  event.preventDefault();
  loadReports();
});
document.getElementById("clear-report-filters").addEventListener("click", () => {
  resetReportDates();
  document.getElementById("report-building").value = "";
  document.getElementById("report-category").value = "";
  document.getElementById("report-technician").value = "";
  loadReports();
});

async function openAlertsModal() {
  document.getElementById("alerts-modal").hidden = false;
  document.getElementById("alert-form-error").hidden = true;
  try {
    await loadAlerts();
  } catch (error) {
    showToast(readableError(error));
  }
  document.getElementById("alert-title").focus();
}

function closeAlertsModal() {
  document.getElementById("alerts-modal").hidden = true;
}

document.getElementById("alerts-link").addEventListener("click", openAlertsModal);
document.getElementById("alerts-modal-close").addEventListener("click", closeAlertsModal);
document.getElementById("alerts-modal").addEventListener("click", (event) => {
  if (event.target.id === "alerts-modal") closeAlertsModal();
});
document.getElementById("alert-send-email").addEventListener("change", (event) => {
  document.getElementById("alert-audience-field").hidden = !event.currentTarget.checked;
});
document.getElementById("refresh-alerts").addEventListener("click", () => {
  loadAlerts().catch((error) => showToast(readableError(error)));
});
document.getElementById("alert-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const submitButton = form.querySelector('button[type="submit"]');
  const sendEmail = document.getElementById("alert-send-email").checked;
  if (sendEmail && !window.confirm("Publish this banner and send the email alert now? Email delivery cannot be recalled.")) return;
  submitButton.disabled = true;
  submitButton.textContent = sendEmail ? "Publishing and emailing…" : "Publishing…";
  document.getElementById("alert-form-error").hidden = true;
  try {
    const response = await apiFetch("/api/alerts/", {
      method: "POST",
      body: JSON.stringify({
        severity: document.getElementById("alert-severity").value,
        title: document.getElementById("alert-title").value.trim(),
        message: document.getElementById("alert-message").value.trim(),
        ends_at: document.getElementById("alert-ends-at").value || null,
        send_email: sendEmail,
        email_audience: document.getElementById("alert-email-audience").value,
      }),
    });
    form.reset();
    document.getElementById("alert-audience-field").hidden = true;
    await loadAlerts();
    if (response.email_result?.sent) {
      showToast(`Alert published and emailed to ${response.email_result.recipient_count} recipients.`);
    } else if (sendEmail) {
      showToast("Banner published, but email was not sent. Check the Gmail configuration.");
    } else {
      showToast("Service alert published on the staff portal.");
    }
  } catch (error) {
    showFormError("alert-form-error", error);
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = "Publish alert";
  }
});

document.getElementById("queue-filters").addEventListener("click", (event) => {
  const button = event.target.closest("[data-filter]");
  if (!button) return;
  activeFilter = button.dataset.filter;
  document.querySelectorAll(".queue-button").forEach((item) => item.classList.toggle("active", item === button));
  renderTechTicketList();
});

document.getElementById("advanced-filter-toggle").addEventListener("click", (event) => {
  const panel = document.getElementById("advanced-filters");
  panel.hidden = !panel.hidden;
  event.currentTarget.setAttribute("aria-expanded", String(!panel.hidden));
});

["priority", "building", "category"].forEach((field) => {
  document.getElementById(`filter-${field}`).addEventListener("change", (event) => {
    advancedFilters[field] = event.currentTarget.value;
    const activeCount = Object.values(advancedFilters).filter(Boolean).length;
    document.getElementById("advanced-filter-toggle").textContent = activeCount ? `Filter (${activeCount})` : "Filter";
    renderTechTicketList();
  });
});

document.getElementById("clear-advanced-filters").addEventListener("click", () => {
  advancedFilters = { priority: "", building: "", category: "" };
  document.getElementById("filter-priority").value = "";
  document.getElementById("filter-building").value = "";
  document.getElementById("filter-category").value = "";
  document.getElementById("advanced-filter-toggle").textContent = "Filter";
  renderTechTicketList();
});

ticketSearch.addEventListener("input", renderTechTicketList);

document.getElementById("reset-demo").addEventListener("click", async () => {
  try {
    if (currentSession.authenticated) await loadTickets();
    renderStaffNavigation();
    if (PORTAL_MODE === "tech") renderTechWorkspace();
    showToast("Tickets refreshed.");
  } catch (error) {
    showToast(readableError(error));
  }
});

initializePortal().catch((error) => {
  applySessionToUi();
  showToast(readableError(error));
});

window.setInterval(() => {
  refreshTechnicianWorkspaceQuietly().catch((error) => {
    console.warn("Could not refresh technician conversations", error);
  });
}, 30000);
