// Compliance Worker — daily audit summary. Counts the previous day's
// interactions, drafts, and stage transitions and appends a digest row to
// audit_log for review in the dashboard.

import type { Env } from "../api/types.ts";
import { appendAudit, listAudit, listDrafts, listInteractions, stageCounts } from "../api/db.ts";

async function run(env: Env): Promise<Record<string, unknown>> {
  const since = new Date(Date.now() - 86_400_000).toISOString().replace("Z", "");
  const interactions = await listInteractions(env.DB, undefined, 1000);
  const recent = interactions.filter((i) => i.sent_at >= since);
  const outbound = recent.filter((i) => i.direction === "outbound");
  const inbound = recent.filter((i) => i.direction === "inbound");
  const unreviewed = outbound.filter((i) => !i.reviewed_by_human && i.compliance_notes !== "stage-transition");

  const pendingDrafts = await listDrafts(env.DB, "pending");
  const stages = await stageCounts(env.DB);

  const summary = {
    window_start: since,
    outbound_24h: outbound.length,
    inbound_24h: inbound.length,
    unreviewed_outbound_24h: unreviewed.length,
    pending_drafts: pendingDrafts.length,
    stage_counts: stages,
  };
  await appendAudit(env.DB, "daily_compliance_summary", "Daily compliance digest", summary);

  // Lightweight retention: keep audit log under a soft cap.
  const all = await listAudit(env.DB, 5000);
  if (all.length > 2000) {
    // Just log the warning — don't auto-delete audit history.
    await appendAudit(env.DB, "audit_retention_warning",
      `Audit log has ${all.length} entries; consider exporting/archiving.`, { count: all.length });
  }
  return summary;
}

export default {
  async scheduled(_event: ScheduledController, env: Env, ctx: ExecutionContext) {
    ctx.waitUntil(run(env).then((r) => console.log("compliance-rotate", r)));
  },
  async fetch(_req: Request, env: Env) {
    const r = await run(env);
    return Response.json({ ok: true, ...r });
  },
};
