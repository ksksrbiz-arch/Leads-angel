// Researcher Worker — nightly enrichment pass on SEED leads.
//
// Rule-based only (no LLM): infers sector_fit / is_passive_interest from bio
// keywords when those flags are still NULL, then promotes the lead to
// RESEARCHED so the qualifier can pick it up. To plug in an LLM, replace
// `enrichLead` with a call to your provider and write the result back.

import type { Env, Lead } from "../api/types.ts";
import { nowIso } from "../api/types.ts";
import { appendAudit, listLeads, upsertLead } from "../api/db.ts";
import { PASSIVE_KEYWORDS, SECTOR_KEYWORDS, applyScore } from "../api/scorer.ts";

function enrichLead(lead: Lead): boolean {
  const text = [lead.bio_snippet, lead.notes, lead.title, lead.company]
    .filter((s) => !!s)
    .join(" ")
    .toLowerCase();
  let changed = false;
  if (lead.sector_fit === null && SECTOR_KEYWORDS.some((kw) => text.includes(kw))) {
    lead.sector_fit = true;
    changed = true;
  }
  if (
    lead.is_passive_interest === null &&
    PASSIVE_KEYWORDS.some((kw) => text.includes(kw))
  ) {
    lead.is_passive_interest = true;
    changed = true;
  }
  return changed;
}

async function run(env: Env): Promise<{ processed: number; promoted: number }> {
  const seeds = await listLeads(env.DB, { stage: "seed" });
  let promoted = 0;
  for (const lead of seeds) {
    enrichLead(lead);
    applyScore(lead);
    lead.stage = "researched";
    lead.updated_at = nowIso();
    await upsertLead(env.DB, lead);
    promoted++;
  }
  await appendAudit(env.DB, "cron_researcher", `Researcher pass: ${promoted} leads promoted`, {
    processed: seeds.length,
    promoted,
  });
  return { processed: seeds.length, promoted };
}

export default {
  async scheduled(_event: ScheduledController, env: Env, ctx: ExecutionContext) {
    ctx.waitUntil(run(env).then((r) => console.log("researcher", r)));
  },
  async fetch(_req: Request, env: Env) {
    // Manual trigger for testing: GET / runs one pass.
    const r = await run(env);
    return Response.json({ ok: true, ...r });
  },
};
