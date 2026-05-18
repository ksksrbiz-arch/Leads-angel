// Follow-up Worker — every 6h, scan active leads (OUTREACH_SENT / NURTURE)
// that haven't been contacted in 7+ days and queue a follow-up draft for
// human review. NEVER auto-sends — drafts land in draft_queue.

import type { Draft, Env, Lead } from "../api/types.ts";
import { nowIso } from "../api/types.ts";
import {
  appendAudit,
  listDrafts,
  listLeads,
  queueDraft,
} from "../api/db.ts";
import { draftMessage } from "../api/outreach.ts";

const FOLLOWUP_DAYS = 7;
const SECOND_FOLLOWUP_DAYS = 14;

function daysAgo(iso: string | null): number {
  if (!iso) return Infinity;
  return (Date.now() - new Date(iso + (iso.endsWith("Z") ? "" : "Z")).getTime()) / 86_400_000;
}

function chooseTemplate(lead: Lead, existingDrafts: Draft[]): string {
  const sentFollowups = existingDrafts.filter(
    (d) => d.lead_id === lead.id && d.status === "approved",
  );
  if (sentFollowups.some((d) => d.template_name === "follow_up_1")) {
    return "follow_up_2";
  }
  return "follow_up_1";
}

async function run(env: Env): Promise<{ scanned: number; queued: number }> {
  const all = await listLeads(env.DB);
  const active = all.filter(
    (l) => l.stage === "outreach_sent" || l.stage === "nurture",
  );
  const pending = await listDrafts(env.DB, "pending");
  const approved = await listDrafts(env.DB, "approved");
  const pendingByLead = new Set(pending.map((d) => d.lead_id));

  let queued = 0;
  for (const lead of active) {
    if (pendingByLead.has(lead.id)) continue; // already have a queued draft
    const age = daysAgo(lead.last_contacted_at);
    const threshold =
      lead.stage === "nurture" ? SECOND_FOLLOWUP_DAYS : FOLLOWUP_DAYS;
    if (age < threshold) continue;
    const template = chooseTemplate(lead, approved);
    const msg = draftMessage(lead, template, "email");
    await queueDraft(env.DB, {
      lead_id: lead.id,
      template_name: msg.template_name,
      channel: msg.channel,
      subject: msg.subject,
      body: msg.body,
      compliance_flag: msg.compliance_flag,
    });
    queued++;
  }

  await appendAudit(env.DB, "cron_followup", `Follow-up: ${queued} drafts queued`, {
    scanned: active.length,
    queued,
    threshold_days: FOLLOWUP_DAYS,
    timestamp: nowIso(),
  });
  return { scanned: active.length, queued };
}

export default {
  async scheduled(_event: ScheduledController, env: Env, ctx: ExecutionContext) {
    ctx.waitUntil(run(env).then((r) => console.log("followup", r)));
  },
  async fetch(_req: Request, env: Env) {
    const r = await run(env);
    return Response.json({ ok: true, ...r });
  },
};
