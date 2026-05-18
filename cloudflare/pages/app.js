// Leads Angel — vanilla-JS SPA for the Cloudflare Pages dashboard.
// Reads /api/* from the configured Workers URL with a bearer token kept in
// localStorage. No build step.

const STAGES = [
  "seed",
  "researched",
  "qualified",
  "outreach_sent",
  "nurture",
  "engaged",
  "materials_sent",
  "meeting",
  "closing",
  "invested",
  "disqualified",
  "archived",
];

const INVESTOR_TYPES = [
  "angel",
  "vc_partner",
  "family_office",
  "high_net_worth",
  "strategic",
  "unknown",
];

const TEMPLATES = ["cold_email", "follow_up_1", "follow_up_2", "materials_intro"];

// ---------------------------------------------------------------------------
// Config / API client
// ---------------------------------------------------------------------------

const cfg = {
  get base() { return localStorage.getItem("la_api_base") || ""; },
  set base(v) { localStorage.setItem("la_api_base", v.replace(/\/$/, "")); },
  get token() { return localStorage.getItem("la_api_token") || ""; },
  set token(v) { localStorage.setItem("la_api_token", v); },
  clear() {
    localStorage.removeItem("la_api_base");
    localStorage.removeItem("la_api_token");
  },
};

async function api(path, opts = {}) {
  if (!cfg.base || !cfg.token) throw new Error("API not configured");
  const res = await fetch(cfg.base + path, {
    ...opts,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${cfg.token}`,
      ...(opts.headers || {}),
    },
  });
  const ct = res.headers.get("content-type") || "";
  const body = ct.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    const msg = typeof body === "object" && body && body.error ? body.error : `HTTP ${res.status}`;
    throw new Error(msg);
  }
  return body;
}

// ---------------------------------------------------------------------------
// DOM helpers
// ---------------------------------------------------------------------------

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "html") el.innerHTML = v;
    else if (k.startsWith("on") && typeof v === "function") {
      el.addEventListener(k.slice(2).toLowerCase(), v);
    } else if (k === "checked" || k === "disabled" || k === "hidden") {
      if (v) el.setAttribute(k, "");
    } else {
      el.setAttribute(k, String(v));
    }
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

function toast(msg, kind = "ok") {
  const t = h("div", { class: `toast ${kind}` }, msg);
  document.body.append(t);
  setTimeout(() => t.remove(), 4000);
}

function escape(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function scoreClass(s) {
  if (s === null || s === undefined) return "";
  if (s >= 7.5) return "high";
  if (s >= 5.0) return "med";
  return "low";
}

function fmtDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso + (iso.endsWith("Z") ? "" : "Z"));
  return d.toLocaleDateString() + " " + d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

// ---------------------------------------------------------------------------
// Status check
// ---------------------------------------------------------------------------

async function refreshStatus() {
  const badge = $("#apiStatus");
  if (!cfg.base || !cfg.token) {
    badge.textContent = "not configured";
    badge.className = "badge err";
    return false;
  }
  try {
    await api("/api/meta");
    badge.textContent = "connected";
    badge.className = "badge ok";
    return true;
  } catch (e) {
    badge.textContent = "error: " + e.message;
    badge.className = "badge err";
    return false;
  }
}

// ---------------------------------------------------------------------------
// Views
// ---------------------------------------------------------------------------

const view = () => $("#view");

async function renderDashboard() {
  const v = view();
  v.replaceChildren(h("h1", {}, "Dashboard"), h("div", { class: "muted" }, "Loading..."));
  const stats = await api("/api/stats").catch((e) => ({ error: e.message }));
  if (stats.error) { v.replaceChildren(h("h1", {}, "Dashboard"), h("p", { class: "flag" }, stats.error)); return; }

  const cards = h("div", { class: "grid cols-4" },
    statCard("Total leads", stats.total_leads),
    statCard("Avg fit score", stats.avg_fit_score ?? "—"),
    statCard("Outreach sent", stats.total_outreach),
    statCard("Inbound replies", stats.inbound_replies),
  );

  const byStage = h("div", { class: "card" },
    h("h2", {}, "Pipeline by stage"),
    h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Stage"), h("th", {}, "Count"))),
      h("tbody", {},
        ...STAGES.map((s) => h("tr", {},
          h("td", {}, h("span", { class: `stage ${s}` }, s)),
          h("td", {}, String(stats.stage_breakdown?.[s] ?? 0)),
        )),
      ),
    ),
  );

  const drafts = await api("/api/drafts?status=pending").catch(() => ({ drafts: [] }));
  const draftCard = h("div", { class: "card" },
    h("h2", {}, `Pending drafts (${drafts.drafts.length})`),
    drafts.drafts.length === 0
      ? h("p", { class: "muted" }, "No drafts awaiting review.")
      : h("p", {}, h("a", { href: "#/followups" }, "Review in Follow-ups →")),
  );

  v.replaceChildren(h("h1", {}, "Dashboard"), cards, h("div", { class: "grid cols-2", style: "margin-top: 16px" }, byStage, draftCard));
}

function statCard(label, value) {
  return h("div", { class: "card stat" },
    h("div", { class: "label" }, label),
    h("div", { class: "value" }, String(value ?? "—")),
  );
}

async function renderLeads() {
  const v = view();
  v.replaceChildren(h("h1", {}, "All Leads"), h("div", { class: "muted" }, "Loading..."));

  const params = new URLSearchParams(window.location.hash.split("?")[1] || "");
  const stage = params.get("stage") || "";
  const minScore = params.get("min_score") || "";

  const filterBar = h("div", { class: "card row", style: "margin-bottom: 12px; align-items: end" },
    h("label", { style: "flex: 1" }, "Stage",
      stageSelect(stage, (val) => { setQuery({ stage: val, min_score: minScore }); renderLeads(); }),
    ),
    h("label", { style: "flex: 1" }, "Min fit score",
      h("input", { type: "number", min: "0", max: "10", step: "0.1", value: minScore,
        oninput: (e) => { setQuery({ stage, min_score: e.target.value }); }, onchange: () => renderLeads() }),
    ),
    h("button", { onclick: () => { setQuery({}); renderLeads(); } }, "Clear"),
  );

  const q = new URLSearchParams();
  if (stage) q.set("stage", stage);
  if (minScore) q.set("min_score", minScore);
  const data = await api(`/api/leads?${q.toString()}`).catch((e) => ({ error: e.message }));
  if (data.error) {
    v.replaceChildren(h("h1", {}, "All Leads"), filterBar, h("p", { class: "flag" }, data.error));
    return;
  }

  const table = data.leads.length === 0
    ? h("div", { class: "empty" }, "No leads yet. Click ", h("a", { href: "#/add" }, "Add Lead"), " to create one.")
    : h("table", {},
        h("thead", {}, h("tr", {},
          h("th", {}, "Name"), h("th", {}, "Company"), h("th", {}, "Source"),
          h("th", {}, "Stage"), h("th", {}, "Score"), h("th", {}, "Last contact"),
          h("th", {}, "Actions"),
        )),
        h("tbody", {}, ...data.leads.map(leadRow)),
      );
  v.replaceChildren(h("h1", {}, `All Leads (${data.leads.length})`), filterBar, table);
}

function leadRow(lead) {
  return h("tr", {},
    h("td", {}, `${lead.first_name} ${lead.last_name}`.trim() || h("span", { class: "muted" }, "—"),
      lead.email ? h("div", { class: "muted", style: "font-size:11px" }, lead.email) : null),
    h("td", {}, lead.company || h("span", { class: "muted" }, "—"),
      lead.title ? h("div", { class: "muted", style: "font-size:11px" }, lead.title) : null),
    h("td", {}, lead.source || h("span", { class: "muted" }, "—")),
    h("td", {}, h("span", { class: `stage ${lead.stage}` }, lead.stage)),
    h("td", {}, lead.fit_score === null ? h("span", { class: "muted" }, "—") :
      h("span", { class: `score ${scoreClass(lead.fit_score)}` }, lead.fit_score.toFixed(1))),
    h("td", {}, fmtDate(lead.last_contacted_at)),
    h("td", {}, h("div", { class: "row" },
      h("button", { onclick: () => openLeadDetail(lead.id) }, "Open"),
      h("button", { onclick: () => rescore(lead.id) }, "Re-score"),
    )),
  );
}

async function rescore(id) {
  try {
    await api(`/api/leads/${id}/score`, { method: "POST" });
    toast("Re-scored");
    renderLeads();
  } catch (e) { toast(e.message, "err"); }
}

async function openLeadDetail(id) {
  window.location.hash = `#/lead/${id}`;
}

async function renderLeadDetail(id) {
  const v = view();
  v.replaceChildren(h("h1", {}, "Lead"), h("div", { class: "muted" }, "Loading..."));
  let res;
  try { res = await api(`/api/leads/${id}`); } catch (e) {
    v.replaceChildren(h("h1", {}, "Lead"), h("p", { class: "flag" }, e.message));
    return;
  }
  const lead = res.lead;
  const interactions = (await api(`/api/interactions?lead_id=${id}`).catch(() => ({ interactions: [] }))).interactions;

  const advanceSel = h("select", {},
    ...STAGES.map((s) => h("option", { value: s, selected: s === lead.stage ? "" : null }, s)),
  );

  v.replaceChildren(
    h("h1", {}, `${lead.first_name} ${lead.last_name}`.trim() || "(no name)"),
    h("div", { class: "grid cols-2" },
      h("div", { class: "card" },
        h("h2", {}, "Identity"),
        kv("Email", lead.email),
        kv("LinkedIn", lead.linkedin_url),
        kv("Company", lead.company),
        kv("Title", lead.title),
        kv("Location", lead.location),
        kv("Source", lead.source),
        kv("Investor type", lead.investor_type),
      ),
      h("div", { class: "card" },
        h("h2", {}, "Qualification"),
        kv("Stage", h("span", { class: `stage ${lead.stage}` }, lead.stage)),
        kv("Fit score", lead.fit_score === null ? "—" :
          h("span", { class: `score ${scoreClass(lead.fit_score)}` }, lead.fit_score.toFixed(1))),
        kv("Accredited", trib(lead.is_accredited)),
        kv("Passive interest", trib(lead.is_passive_interest)),
        kv("Sector fit", trib(lead.sector_fit)),
        kv("Check range", lead.typical_check_min || lead.typical_check_max ?
          `$${(lead.typical_check_min ?? 0).toLocaleString()} – $${(lead.typical_check_max ?? 0).toLocaleString()}` : "—"),
        kv("Consented", lead.consented_to_contact ? "yes" : "no"),
        h("div", { style: "margin-top: 12px" },
          h("label", {}, "Advance to stage", advanceSel),
          h("button", { class: "primary", onclick: async () => {
            try {
              await api(`/api/leads/${id}/advance`, { method: "POST", body: JSON.stringify({ stage: advanceSel.value }) });
              toast("Stage advanced"); renderLeadDetail(id);
            } catch (e) { toast(e.message, "err"); }
          } }, "Advance"),
        ),
      ),
    ),
    h("div", { class: "card", style: "margin-top: 12px" },
      h("h2", {}, "Bio / notes"),
      h("p", {}, lead.bio_snippet || h("span", { class: "muted" }, "(none)")),
      lead.notes ? h("p", { class: "muted" }, lead.notes) : null,
      h("h2", { style: "margin-top: 16px" }, "Score reasoning"),
      h("pre", {}, lead.score_reasoning || "(unscored)"),
    ),
    h("div", { class: "card", style: "margin-top: 12px" },
      h("h2", {}, `Interactions (${interactions.length})`),
      interactions.length === 0 ? h("p", { class: "muted" }, "No interactions logged.") :
        h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, "When"), h("th", {}, "Dir"), h("th", {}, "Channel"),
            h("th", {}, "Subject"), h("th", {}, "Reviewed"))),
          h("tbody", {}, ...interactions.map((i) => h("tr", {},
            h("td", {}, fmtDate(i.sent_at)),
            h("td", {}, i.direction),
            h("td", {}, i.channel),
            h("td", {}, i.subject),
            h("td", {}, i.reviewed_by_human ? "✓" : ""),
          ))),
        ),
    ),
  );
}

function kv(label, value) {
  return h("div", { style: "margin-bottom: 8px" },
    h("div", { class: "muted", style: "font-size: 11px; text-transform: uppercase; letter-spacing: 0.5px" }, label),
    h("div", {}, value instanceof Node ? value : (value ?? h("span", { class: "muted" }, "—"))),
  );
}

function trib(v) {
  if (v === true) return "yes";
  if (v === false) return "no";
  return h("span", { class: "muted" }, "unknown");
}

function stageSelect(current, onChange) {
  const sel = h("select", { onchange: (e) => onChange(e.target.value) },
    h("option", { value: "" }, "(any stage)"),
    ...STAGES.map((s) => h("option", { value: s, selected: s === current ? "" : null }, s)),
  );
  return sel;
}

// ---------------------------------------------------------------------------
// Add Lead
// ---------------------------------------------------------------------------

async function renderAdd() {
  const v = view();
  const form = h("form", { class: "card", onsubmit: async (e) => {
    e.preventDefault();
    const data = formData(form);
    try {
      const res = await api("/api/leads", { method: "POST", body: JSON.stringify(data) });
      toast(`Added — score ${res.lead.fit_score?.toFixed(1) ?? "—"}`);
      form.reset();
    } catch (err) { toast(err.message, "err"); }
  } },
    h("div", { class: "grid cols-2" },
      labelInput("first_name", "First name", "text", true),
      labelInput("last_name", "Last name", "text"),
      labelInput("email", "Email", "email"),
      labelInput("linkedin_url", "LinkedIn URL", "url"),
      labelInput("company", "Company", "text"),
      labelInput("title", "Title", "text"),
      labelInput("location", "Location", "text"),
      labelInput("source", "Source", "text", false, "OEN / referral / cold / ..."),
    ),
    h("div", { class: "grid cols-3" },
      h("label", {}, "Investor type",
        h("select", { name: "investor_type" },
          ...INVESTOR_TYPES.map((t) => h("option", { value: t }, t))),
      ),
      labelInput("typical_check_min", "Check min ($)", "number"),
      labelInput("typical_check_max", "Check max ($)", "number"),
    ),
    h("div", { class: "grid cols-3" },
      triCheck("is_accredited", "Accredited"),
      triCheck("is_passive_interest", "Passive interest"),
      triCheck("sector_fit", "Sector fit"),
    ),
    h("label", {}, "Bio snippet",
      h("textarea", { name: "bio_snippet", rows: "3", placeholder: "Public bio / about text" }),
    ),
    h("label", {}, "Notes",
      h("textarea", { name: "notes", rows: "2" }),
    ),
    h("div", { class: "row" },
      checkbox("consented_to_contact", "Consented to contact"),
      checkbox("accreditation_verified", "Accreditation verified"),
    ),
    h("div", { class: "row" },
      h("button", { type: "submit", class: "primary" }, "Add & score"),
      h("button", { type: "reset" }, "Reset"),
    ),
  );
  v.replaceChildren(h("h1", {}, "Add Lead"), form);
}

function labelInput(name, label, type = "text", required = false, placeholder = "") {
  return h("label", {}, label, required ? h("span", { class: "req" }, " *") : null,
    h("input", { type, name, required: required || null, placeholder }),
  );
}

function checkbox(name, label) {
  return h("label", { style: "display: flex; align-items: center; gap: 6px; margin: 0" },
    h("input", { type: "checkbox", name, style: "width: auto" }), label);
}

function triCheck(name, label) {
  return h("label", {}, label,
    h("select", { name },
      h("option", { value: "" }, "(unknown)"),
      h("option", { value: "true" }, "yes"),
      h("option", { value: "false" }, "no"),
    ),
  );
}

function formData(form) {
  const fd = new FormData(form);
  const out = {};
  for (const [k, v] of fd.entries()) {
    if (v === "") continue;
    if (["typical_check_min", "typical_check_max"].includes(k)) out[k] = Number(v);
    else if (["is_accredited", "is_passive_interest", "sector_fit"].includes(k)) out[k] = v === "true";
    else out[k] = v;
  }
  // checkboxes — FormData omits unchecked
  for (const cb of ["consented_to_contact", "accreditation_verified"]) {
    out[cb] = !!fd.get(cb);
  }
  return out;
}

// ---------------------------------------------------------------------------
// Draft
// ---------------------------------------------------------------------------

async function renderDraft() {
  const v = view();
  v.replaceChildren(h("h1", {}, "Draft Outreach"), h("div", { class: "muted" }, "Loading leads..."));
  const data = await api("/api/leads").catch((e) => ({ error: e.message }));
  if (data.error) { v.replaceChildren(h("h1", {}, "Draft Outreach"), h("p", { class: "flag" }, data.error)); return; }

  const leadSel = h("select", {}, ...data.leads.map((l) =>
    h("option", { value: l.id }, `${l.first_name} ${l.last_name}`.trim() || l.id.slice(0, 8))));
  const tplSel = h("select", {}, ...TEMPLATES.map((t) => h("option", { value: t }, t)));
  const channelSel = h("select", {},
    ...["email", "linkedin", "phone", "intro", "event", "other"].map((c) => h("option", { value: c }, c)));
  const preview = h("div", { class: "preview" }, "Select a lead and template, then click Preview.");
  const flag = h("div", {});

  async function doPreview(queue) {
    if (!leadSel.value) { toast("No lead selected", "err"); return; }
    try {
      const res = await api(`/api/leads/${leadSel.value}/draft`, {
        method: "POST",
        body: JSON.stringify({ template: tplSel.value, channel: channelSel.value, queue }),
      });
      if (queue) {
        toast("Draft queued for review");
        return;
      }
      const m = res.message;
      preview.replaceChildren(
        h("div", { class: "muted" }, `Subject: ${m.subject}`),
        h("hr"),
        document.createTextNode(m.body),
      );
      flag.replaceChildren(m.compliance_flag
        ? h("p", { class: "flag" }, "⛔ ", m.compliance_flag)
        : h("p", { class: "muted" }, "✓ No automated compliance flags."));
    } catch (e) { toast(e.message, "err"); }
  }

  v.replaceChildren(
    h("h1", {}, "Draft Outreach"),
    h("div", { class: "card" },
      h("div", { class: "grid cols-3" },
        h("label", {}, "Lead", leadSel),
        h("label", {}, "Template", tplSel),
        h("label", {}, "Channel", channelSel),
      ),
      h("div", { class: "row" },
        h("button", { class: "primary", onclick: () => doPreview(false) }, "Preview"),
        h("button", { onclick: () => doPreview(true) }, "Queue for review"),
      ),
      flag,
      preview,
      h("p", { class: "hint", style: "margin-top: 12px" },
        "⚠ Drafts are never auto-sent. \"Queue for review\" stores it for approval; \"Approve\" on the Follow-ups page logs it as a reviewed outbound interaction. You still send the actual email manually."),
    ),
  );
}

// ---------------------------------------------------------------------------
// Follow-ups + draft queue
// ---------------------------------------------------------------------------

async function renderFollowups() {
  const v = view();
  v.replaceChildren(h("h1", {}, "Follow-ups"), h("div", { class: "muted" }, "Loading..."));
  const [dueRes, draftsRes] = await Promise.all([
    api("/api/followups?days=7").catch((e) => ({ error: e.message })),
    api("/api/drafts?status=pending").catch(() => ({ drafts: [] })),
  ]);
  if (dueRes.error) { v.replaceChildren(h("h1", {}, "Follow-ups"), h("p", { class: "flag" }, dueRes.error)); return; }

  const dueCard = h("div", { class: "card" },
    h("h2", {}, `Due for follow-up (${dueRes.leads.length})`),
    dueRes.leads.length === 0
      ? h("p", { class: "muted" }, "No active leads due for follow-up.")
      : h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, "Name"), h("th", {}, "Stage"), h("th", {}, "Last contact"), h("th", {}, ""))),
          h("tbody", {}, ...dueRes.leads.map((l) => h("tr", {},
            h("td", {}, `${l.first_name} ${l.last_name}`.trim()),
            h("td", {}, h("span", { class: `stage ${l.stage}` }, l.stage)),
            h("td", {}, fmtDate(l.last_contacted_at)),
            h("td", {}, h("button", { onclick: () => { window.location.hash = `#/lead/${l.id}`; } }, "Open")),
          ))),
        ),
  );

  const queueCard = h("div", { class: "card", style: "margin-top: 12px" },
    h("h2", {}, `Pending drafts (${draftsRes.drafts.length})`),
    draftsRes.drafts.length === 0
      ? h("p", { class: "muted" }, "Nothing queued. The followup Worker queues drafts on its 6h cron.")
      : h("div", {}, ...draftsRes.drafts.map(draftCard)),
  );

  v.replaceChildren(h("h1", {}, "Follow-ups"), dueCard, queueCard);
}

function draftCard(d) {
  return h("div", { class: "card", style: "margin-bottom: 8px" },
    h("div", { class: "row", style: "justify-content: space-between" },
      h("div", {},
        h("strong", {}, d.template_name),
        " — ",
        h("span", { class: "muted" }, d.channel),
        " — ",
        h("span", { class: "muted" }, fmtDate(d.created_at)),
      ),
      h("div", { class: "row" },
        h("button", { class: "success", onclick: async () => {
          try { await api(`/api/drafts/${d.id}/approve`, { method: "POST" }); toast("Logged as approved outreach"); renderFollowups(); }
          catch (e) { toast(e.message, "err"); } } }, "Approve"),
        h("button", { class: "danger", onclick: async () => {
          try { await api(`/api/drafts/${d.id}/dismiss`, { method: "POST" }); toast("Dismissed"); renderFollowups(); }
          catch (e) { toast(e.message, "err"); } } }, "Dismiss"),
      ),
    ),
    h("div", { class: "muted", style: "margin-top: 6px" }, `Subject: ${d.subject}`),
    d.compliance_flag ? h("div", { class: "flag" }, "⛔ ", d.compliance_flag) : null,
    h("pre", { style: "margin-top: 8px" }, d.body),
  );
}

// ---------------------------------------------------------------------------
// Compliance
// ---------------------------------------------------------------------------

async function renderCompliance() {
  const v = view();
  v.replaceChildren(h("h1", {}, "Compliance audit log"), h("div", { class: "muted" }, "Loading..."));
  const data = await api("/api/compliance?limit=200").catch((e) => ({ error: e.message }));
  if (data.error) { v.replaceChildren(h("h1", {}, "Compliance audit log"), h("p", { class: "flag" }, data.error)); return; }

  const table = data.audit_log.length === 0
    ? h("div", { class: "empty" }, "No audit events yet. Scheduled workers will start populating this.")
    : h("table", {},
        h("thead", {}, h("tr", {}, h("th", {}, "When"), h("th", {}, "Event"), h("th", {}, "Summary"), h("th", {}, "Details"))),
        h("tbody", {}, ...data.audit_log.map((e) => h("tr", {},
          h("td", {}, fmtDate(e.created_at)),
          h("td", {}, h("code", {}, e.event_type)),
          h("td", {}, e.summary),
          h("td", {}, h("pre", { style: "margin: 0; font-size: 11px" }, e.details)),
        ))),
      );

  const notice = h("div", { class: "card", style: "margin-bottom: 12px" },
    h("h2", {}, "⚖️ Reg D compliance reminder"),
    h("ul", {},
      h("li", {}, "All outreach must be human-reviewed before sending (this dashboard never auto-sends)."),
      h("li", {}, h("strong", {}, "506(b):"), " no general solicitation; pre-existing relationships only."),
      h("li", {}, h("strong", {}, "506(c):"), " general solicitation permitted, strict accreditation verification required."),
      h("li", {}, "File SEC Form D + Oregon DFR notice within 15 days of first sale."),
    ),
  );

  v.replaceChildren(h("h1", {}, "Compliance audit log"), notice, table);
}

// ---------------------------------------------------------------------------
// Router
// ---------------------------------------------------------------------------

function setQuery(obj) {
  const path = window.location.hash.split("?")[0];
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(obj)) {
    if (v !== "" && v !== null && v !== undefined) q.set(k, String(v));
  }
  const qs = q.toString();
  history.replaceState(null, "", path + (qs ? "?" + qs : ""));
}

async function route() {
  if (!cfg.base || !cfg.token) {
    $("#config-section").hidden = false;
    view().replaceChildren();
    return;
  }
  $("#config-section").hidden = true;

  const hash = window.location.hash.replace(/^#\//, "").split("?")[0] || "dashboard";
  $$("#nav a").forEach((a) => a.classList.toggle("active", a.dataset.view === hash || (hash.startsWith("lead/") && a.dataset.view === "leads")));

  try {
    if (hash === "dashboard") return await renderDashboard();
    if (hash === "leads") return await renderLeads();
    if (hash === "add") return await renderAdd();
    if (hash === "draft") return await renderDraft();
    if (hash === "followups") return await renderFollowups();
    if (hash === "compliance") return await renderCompliance();
    if (hash.startsWith("lead/")) return await renderLeadDetail(hash.slice(5));
    window.location.hash = "#/dashboard";
  } catch (e) {
    view().replaceChildren(h("p", { class: "flag" }, "Error: " + e.message));
  }
}

// ---------------------------------------------------------------------------
// Init
// ---------------------------------------------------------------------------

function initConfig() {
  $("#apiBase").value = cfg.base;
  $("#apiToken").value = cfg.token;

  $("#configBtn").addEventListener("click", () => {
    const sec = $("#config-section");
    sec.hidden = !sec.hidden;
  });

  $("#saveConfig").addEventListener("click", async () => {
    cfg.base = $("#apiBase").value.trim();
    cfg.token = $("#apiToken").value.trim();
    const ok = await refreshStatus();
    if (ok) {
      toast("Connected!");
      $("#config-section").hidden = true;
      if (!window.location.hash) window.location.hash = "#/dashboard";
      route();
    }
  });

  $("#clearConfig").addEventListener("click", () => {
    cfg.clear();
    $("#apiBase").value = "";
    $("#apiToken").value = "";
    refreshStatus();
    toast("Cleared");
    route();
  });
}

window.addEventListener("hashchange", route);
initConfig();
refreshStatus().then(() => {
  if (!window.location.hash) window.location.hash = "#/dashboard";
  route();
});
