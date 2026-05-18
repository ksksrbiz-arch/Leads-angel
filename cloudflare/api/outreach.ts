// TypeScript port of leads_angel/outreach.py. Renders {{var}} templates and
// runs the same automated compliance scan.

import type { Lead, OutreachChannel } from "./types.ts";
import { TEMPLATES } from "./templates.ts";

export interface DraftMessage {
  lead_id: string;
  template_name: string;
  channel: OutreachChannel;
  subject: string;
  body: string;
  requires_human_review: true;
  compliance_flag: string;
}

const SOLICITATION_PHRASES = [
  "guaranteed return",
  "guaranteed profit",
  "risk-free",
  "no risk",
  "invest now",
  "limited time offer",
  "everyone is invited",
  "open to all investors",
];

function fmtMoney(n: number): string {
  return "$" + n.toLocaleString("en-US");
}

export function buildLeadContext(lead: Lead): Record<string, string> {
  let check_range = "";
  if (lead.typical_check_min && lead.typical_check_max) {
    check_range = `${fmtMoney(lead.typical_check_min)}–${fmtMoney(lead.typical_check_max)}`;
  } else if (lead.typical_check_max) {
    check_range = `up to ${fmtMoney(lead.typical_check_max)}`;
  }

  const full_name = `${lead.first_name || ""} ${lead.last_name || ""}`.trim();
  return {
    first_name: lead.first_name || "there",
    last_name: lead.last_name || "",
    full_name: full_name || "there",
    company: lead.company || "",
    title: lead.title || "",
    location: lead.location || "",
    source: lead.source || "",
    check_range,
    bio_snippet: lead.bio_snippet || "",
    notes: lead.notes || "",
    raise_amount: "$75,000–$150,000",
    equity_offered: "10% silent equity",
    founder_name: "Anton",
    company_name: "1Commerce LLC",
    pitch_url: "https://1commerce.io/invest",
    one_pager_url: "https://1commerce.io/one-pager.pdf",
    calendar_url: "https://cal.com/1commerce",
    email: "invest@1commerce.io",
  };
}

function render(template: string, ctx: Record<string, string>): string {
  return template.replace(/\{\{([^}]+)\}\}/g, (m, raw) => {
    const key = String(raw).trim();
    return Object.prototype.hasOwnProperty.call(ctx, key) ? ctx[key] : m;
  });
}

export function complianceCheck(body: string, channel: OutreachChannel): string {
  const lower = body.toLowerCase();
  const flags: string[] = [];
  for (const phrase of SOLICITATION_PHRASES) {
    if (lower.includes(phrase)) {
      flags.push(`Potential improper solicitation phrase: '${phrase}'`);
    }
  }
  if (channel === "linkedin" && body.length > 300) {
    flags.push(
      "LinkedIn message is long (>300 chars); consider shortening to reduce ban risk.",
    );
  }
  return flags.join("; ");
}

export function draftMessage(
  lead: Lead,
  templateName: string,
  channel: OutreachChannel = "email",
  extraContext?: Record<string, string>,
): DraftMessage {
  const raw = TEMPLATES[templateName];
  if (!raw) {
    throw new Error(
      `Template '${templateName}' not found. Available: ${Object.keys(TEMPLATES).join(", ")}`,
    );
  }

  const ctx = { ...buildLeadContext(lead), ...(extraContext || {}) };
  const rendered = render(raw, ctx);

  let subject = "";
  let body = rendered;
  if (rendered.startsWith("Subject:")) {
    const idx = rendered.indexOf("\n");
    if (idx > 0) {
      subject = rendered.slice("Subject:".length, idx).trim();
      body = rendered.slice(idx + 1).replace(/^\n+/, "");
    }
  }

  return {
    lead_id: lead.id,
    template_name: templateName,
    channel,
    subject,
    body,
    requires_human_review: true,
    compliance_flag: complianceCheck(body, channel),
  };
}
