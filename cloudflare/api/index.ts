// Leads Angel API Worker. Routes are protected by a bearer token from the
// DASHBOARD_BEARER_TOKEN secret. Set via: `wrangler secret put DASHBOARD_BEARER_TOKEN`.

import { Hono } from "hono";
import { cors } from "hono/cors";

import {
  PIPELINE_STAGES,
  type Env,
  type Lead,
  type PipelineStage,
  nowIso,
  uuid,
} from "./types.ts";
import { applyScore, scoreLead } from "./scorer.ts";
import { draftMessage } from "./outreach.ts";
import { TEMPLATE_NAMES } from "./templates.ts";
import {
  addInteraction,
  appendAudit,
  deleteLead,
  getDraft,
  getLead,
  listAudit,
  listDrafts,
  listInteractions,
  listLeads,
  outreachStats,
  queueDraft,
  stageCounts,
  updateDraftStatus,
  upsertLead,
} from "./db.ts";

const app = new Hono<{ Bindings: Env }>();

app.use(
  "*",
  cors({
    origin: "*",
    allowMethods: ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allowHeaders: ["Authorization", "Content-Type"],
  }),
);

// Constant-time string compare (best-effort) to avoid timing leaks on token.
function safeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return diff === 0;
}

// Bearer-token auth applied to all /api/* routes.
app.use("/api/*", async (c, next) => {
  const expected = c.env.DASHBOARD_BEARER_TOKEN;
  if (!expected) {
    return c.json(
      { error: "DASHBOARD_BEARER_TOKEN is not configured on the Worker." },
      503,
    );
  }
  const header = c.req.header("Authorization") || "";
  const m = header.match(/^Bearer\s+(.+)$/i);
  if (!m || !safeEqual(m[1], expected)) {
    return c.json({ error: "unauthorized" }, 401);
  }
  await next();
});

// ---------------------------------------------------------------------------
// Health + metadata
// ---------------------------------------------------------------------------

app.get("/", (c) => c.json({ ok: true, app: c.env.APP_NAME || "Leads Angel" }));

app.get("/api/meta", (c) =>
  c.json({
    stages: PIPELINE_STAGES,
    templates: TEMPLATE_NAMES,
  }),
);

// ---------------------------------------------------------------------------
// Leads
// ---------------------------------------------------------------------------

function leadFromInput(input: Partial<Lead>, existing?: Lead): Lead {
  const now = nowIso();
  const base: Lead = existing ?? {
    id: input.id || uuid(),
    first_name: "",
    last_name: "",
    email: null,
    linkedin_url: null,
    company: null,
    title: null,
    location: null,
    investor_type: "unknown",
    stage: "seed",
    source: "",
    is_accredited: null,
    is_passive_interest: null,
    sector_fit: null,
    typical_check_min: null,
    typical_check_max: null,
    notes: "",
    bio_snippet: "",
    fit_score: null,
    score_reasoning: "",
    accreditation_verified: false,
    accreditation_method: "",
    consented_to_contact: false,
    created_at: now,
    updated_at: now,
    last_contacted_at: null,
  };
  const merged: Lead = { ...base, ...input };
  merged.updated_at = now;
  if (!existing) merged.created_at = base.created_at;
  return merged;
}

app.get("/api/leads", async (c) => {
  const stage = c.req.query("stage") as PipelineStage | undefined;
  const minScore = c.req.query("min_score");
  const limit = c.req.query("limit");
  const leads = await listLeads(c.env.DB, {
    stage: stage && (PIPELINE_STAGES as readonly string[]).includes(stage) ? stage : undefined,
    minScore: minScore ? Number(minScore) : undefined,
    limit: limit ? Number(limit) : undefined,
  });
  return c.json({ leads });
});

app.post("/api/leads", async (c) => {
  const body = await c.req.json<Partial<Lead>>();
  const lead = leadFromInput(body);
  if (lead.fit_score === null) applyScore(lead);
  await upsertLead(c.env.DB, lead);
  return c.json({ lead }, 201);
});

app.get("/api/leads/:id", async (c) => {
  const lead = await getLead(c.env.DB, c.req.param("id"));
  if (!lead) return c.json({ error: "not found" }, 404);
  return c.json({ lead });
});

app.put("/api/leads/:id", async (c) => {
  const id = c.req.param("id");
  const existing = await getLead(c.env.DB, id);
  if (!existing) return c.json({ error: "not found" }, 404);
  const body = await c.req.json<Partial<Lead>>();
  const lead = leadFromInput({ ...body, id }, existing);
  await upsertLead(c.env.DB, lead);
  return c.json({ lead });
});

app.delete("/api/leads/:id", async (c) => {
  const ok = await deleteLead(c.env.DB, c.req.param("id"));
  if (!ok) return c.json({ error: "not found" }, 404);
  return c.json({ ok: true });
});

app.post("/api/leads/:id/score", async (c) => {
  const id = c.req.param("id");
  const lead = await getLead(c.env.DB, id);
  if (!lead) return c.json({ error: "not found" }, 404);
  applyScore(lead);
  lead.updated_at = nowIso();
  await upsertLead(c.env.DB, lead);
  return c.json({ lead });
});

app.post("/api/leads/:id/advance", async (c) => {
  const id = c.req.param("id");
  const body = await c.req.json<{ stage: PipelineStage; notes?: string }>();
  if (!(PIPELINE_STAGES as readonly string[]).includes(body.stage)) {
    return c.json({ error: "invalid stage" }, 400);
  }
  const lead = await getLead(c.env.DB, id);
  if (!lead) return c.json({ error: "not found" }, 404);
  const oldStage = lead.stage;
  lead.stage = body.stage;
  lead.updated_at = nowIso();
  if (["outreach_sent", "nurture", "materials_sent"].includes(body.stage)) {
    lead.last_contacted_at = nowIso();
  }
  await upsertLead(c.env.DB, lead);
  await addInteraction(c.env.DB, {
    id: uuid(),
    lead_id: id,
    channel: "other",
    direction: "outbound",
    subject: `Stage transition: ${oldStage} → ${body.stage}`,
    body: body.notes || "",
    template_name: "",
    stage_before: oldStage,
    stage_after: body.stage,
    sent_at: nowIso(),
    reviewed_by_human: false,
    compliance_notes: "stage-transition",
  });
  return c.json({ lead });
});

// ---------------------------------------------------------------------------
// Scoring preview (no persistence)
// ---------------------------------------------------------------------------

app.post("/api/score", async (c) => {
  const body = await c.req.json<Partial<Lead>>();
  const lead = leadFromInput(body);
  const result = scoreLead(lead);
  return c.json(result);
});

// ---------------------------------------------------------------------------
// Outreach drafts (never auto-sent)
// ---------------------------------------------------------------------------

app.post("/api/leads/:id/draft", async (c) => {
  const id = c.req.param("id");
  const body = await c.req.json<{
    template: string;
    channel?: "email" | "linkedin" | "phone" | "intro" | "event" | "inbound" | "other";
    queue?: boolean;
  }>();
  const lead = await getLead(c.env.DB, id);
  if (!lead) return c.json({ error: "not found" }, 404);
  let msg;
  try {
    msg = draftMessage(lead, body.template, body.channel || "email");
  } catch (e) {
    return c.json({ error: (e as Error).message }, 400);
  }
  if (body.queue) {
    const draft = await queueDraft(c.env.DB, {
      lead_id: lead.id,
      template_name: msg.template_name,
      channel: msg.channel,
      subject: msg.subject,
      body: msg.body,
      compliance_flag: msg.compliance_flag,
    });
    return c.json({ draft });
  }
  return c.json({ message: msg });
});

app.get("/api/drafts", async (c) => {
  const status = c.req.query("status") as "pending" | "approved" | "dismissed" | undefined;
  const drafts = await listDrafts(c.env.DB, status);
  return c.json({ drafts });
});

// Approve a queued draft → records the interaction (still NOT sent).
app.post("/api/drafts/:id/approve", async (c) => {
  const id = c.req.param("id");
  const draft = await getDraft(c.env.DB, id);
  if (!draft) return c.json({ error: "not found" }, 404);
  if (draft.status !== "pending") {
    return c.json({ error: `draft already ${draft.status}` }, 409);
  }
  const lead = await getLead(c.env.DB, draft.lead_id);
  if (!lead) return c.json({ error: "lead missing" }, 404);
  await addInteraction(c.env.DB, {
    id: uuid(),
    lead_id: lead.id,
    channel: draft.channel,
    direction: "outbound",
    subject: draft.subject,
    body: draft.body,
    template_name: draft.template_name,
    stage_before: lead.stage,
    stage_after: lead.stage,
    sent_at: nowIso(),
    reviewed_by_human: true,
    compliance_notes: "approved",
  });
  await updateDraftStatus(c.env.DB, id, "approved");
  await appendAudit(c.env.DB, "draft_approved", `Draft ${id} approved`, {
    lead_id: lead.id,
    template: draft.template_name,
  });
  return c.json({ ok: true });
});

app.post("/api/drafts/:id/dismiss", async (c) => {
  const id = c.req.param("id");
  const draft = await getDraft(c.env.DB, id);
  if (!draft) return c.json({ error: "not found" }, 404);
  await updateDraftStatus(c.env.DB, id, "dismissed");
  return c.json({ ok: true });
});

// ---------------------------------------------------------------------------
// Interactions / follow-ups / stats
// ---------------------------------------------------------------------------

app.get("/api/interactions", async (c) => {
  const leadId = c.req.query("lead_id");
  const limit = Number(c.req.query("limit") || 200);
  const interactions = await listInteractions(c.env.DB, leadId, limit);
  return c.json({ interactions });
});

app.get("/api/followups", async (c) => {
  const days = Number(c.req.query("days") || 7);
  const cutoff = new Date(Date.now() - days * 86_400_000).toISOString().replace("Z", "");
  const all = await listLeads(c.env.DB);
  const active = new Set<PipelineStage>(["outreach_sent", "nurture"]);
  const due = all.filter(
    (l) =>
      active.has(l.stage) &&
      (l.last_contacted_at === null || l.last_contacted_at < cutoff),
  );
  return c.json({ leads: due, days });
});

app.get("/api/stats", async (c) => {
  const [counts, outreach, all] = await Promise.all([
    stageCounts(c.env.DB),
    outreachStats(c.env.DB),
    listLeads(c.env.DB),
  ]);
  const scored = all.filter((l) => l.fit_score !== null);
  const avg =
    scored.length === 0
      ? null
      : Math.round(
          (scored.reduce((s, l) => s + (l.fit_score as number), 0) / scored.length) * 100,
        ) / 100;
  return c.json({
    total_leads: all.length,
    stage_breakdown: counts,
    avg_fit_score: avg,
    ...outreach,
  });
});

app.get("/api/compliance", async (c) => {
  const limit = Number(c.req.query("limit") || 200);
  const log = await listAudit(c.env.DB, limit);
  return c.json({ audit_log: log });
});

// ---------------------------------------------------------------------------

app.notFound((c) => c.json({ error: "not found" }, 404));
app.onError((err, c) => {
  console.error("api error", err);
  return c.json({ error: err.message || "internal error" }, 500);
});

export default app;
