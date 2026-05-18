// Qualifier Worker — promotes RESEARCHED leads to QUALIFIED when their
// fit_score meets the threshold, or to DISQUALIFIED if very low.

import type { Env, Lead } from "../api/types.ts";
import { nowIso } from "../api/types.ts";
import { appendAudit, listLeads, upsertLead } from "../api/db.ts";
import { applyScore } from "../api/scorer.ts";

const QUALIFY_THRESHOLD = 6.0;
const DISQUALIFY_THRESHOLD = 2.5;

async function run(
  env: Env,
): Promise<{ processed: number; qualified: number; disqualified: number }> {
  const candidates = await listLeads(env.DB, { stage: "researched" });
  let qualified = 0;
  let disqualified = 0;
  for (const lead of candidates) {
    applyScore(lead);
    const score = lead.fit_score ?? 0;
    if (score >= QUALIFY_THRESHOLD) {
      lead.stage = "qualified";
      qualified++;
    } else if (score < DISQUALIFY_THRESHOLD) {
      lead.stage = "disqualified";
      disqualified++;
    }
    lead.updated_at = nowIso();
    await upsertLead(env.DB, lead);
  }
  await appendAudit(env.DB, "cron_qualifier", `Qualifier: +${qualified} qualified, +${disqualified} disqualified`, {
    processed: candidates.length,
    qualified,
    disqualified,
    qualify_threshold: QUALIFY_THRESHOLD,
    disqualify_threshold: DISQUALIFY_THRESHOLD,
  });
  return { processed: candidates.length, qualified, disqualified };
}

export default {
  async scheduled(_event: ScheduledController, env: Env, ctx: ExecutionContext) {
    ctx.waitUntil(run(env).then((r) => console.log("qualifier", r)));
  },
  async fetch(_req: Request, env: Env) {
    const r = await run(env);
    return Response.json({ ok: true, ...r });
  },
};
