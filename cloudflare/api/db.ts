// D1 access helpers. Bound to env.DB.

import type {
  AuditLogEntry,
  Draft,
  Interaction,
  Lead,
  OutreachChannel,
  PipelineStage,
} from "./types.ts";
import { nowIso, tri, triInt, uuid } from "./types.ts";

type Row = Record<string, unknown>;

function rowToLead(row: Row): Lead {
  return {
    id: row.id as string,
    first_name: (row.first_name as string) ?? "",
    last_name: (row.last_name as string) ?? "",
    email: (row.email as string | null) ?? null,
    linkedin_url: (row.linkedin_url as string | null) ?? null,
    company: (row.company as string | null) ?? null,
    title: (row.title as string | null) ?? null,
    location: (row.location as string | null) ?? null,
    investor_type: ((row.investor_type as string) || "unknown") as Lead["investor_type"],
    stage: ((row.stage as string) || "seed") as PipelineStage,
    source: (row.source as string) ?? "",
    is_accredited: tri(row.is_accredited as number | null),
    is_passive_interest: tri(row.is_passive_interest as number | null),
    sector_fit: tri(row.sector_fit as number | null),
    typical_check_min: (row.typical_check_min as number | null) ?? null,
    typical_check_max: (row.typical_check_max as number | null) ?? null,
    notes: (row.notes as string) ?? "",
    bio_snippet: (row.bio_snippet as string) ?? "",
    fit_score: (row.fit_score as number | null) ?? null,
    score_reasoning: (row.score_reasoning as string) ?? "",
    accreditation_verified: !!(row.accreditation_verified as number),
    accreditation_method: (row.accreditation_method as string) ?? "",
    consented_to_contact: !!(row.consented_to_contact as number),
    created_at: row.created_at as string,
    updated_at: row.updated_at as string,
    last_contacted_at: (row.last_contacted_at as string | null) ?? null,
  };
}

function rowToInteraction(row: Row): Interaction {
  return {
    id: row.id as string,
    lead_id: row.lead_id as string,
    channel: (row.channel as OutreachChannel) ?? "email",
    direction: (row.direction as "outbound" | "inbound") ?? "outbound",
    subject: (row.subject as string) ?? "",
    body: (row.body as string) ?? "",
    template_name: (row.template_name as string) ?? "",
    stage_before: (row.stage_before as PipelineStage | null) ?? null,
    stage_after: (row.stage_after as PipelineStage | null) ?? null,
    sent_at: row.sent_at as string,
    reviewed_by_human: !!(row.reviewed_by_human as number),
    compliance_notes: (row.compliance_notes as string) ?? "",
  };
}

function rowToDraft(row: Row): Draft {
  return {
    id: row.id as string,
    lead_id: row.lead_id as string,
    template_name: row.template_name as string,
    channel: (row.channel as OutreachChannel) ?? "email",
    subject: (row.subject as string) ?? "",
    body: (row.body as string) ?? "",
    compliance_flag: (row.compliance_flag as string) ?? "",
    status: (row.status as Draft["status"]) ?? "pending",
    created_at: row.created_at as string,
    reviewed_at: (row.reviewed_at as string | null) ?? null,
  };
}

export async function upsertLead(db: D1Database, lead: Lead): Promise<void> {
  await db
    .prepare(
      `INSERT INTO leads (
        id, first_name, last_name, email, linkedin_url, company, title, location,
        investor_type, stage, source, is_accredited, is_passive_interest, sector_fit,
        typical_check_min, typical_check_max, notes, bio_snippet, fit_score,
        score_reasoning, accreditation_verified, accreditation_method,
        consented_to_contact, created_at, updated_at, last_contacted_at
      ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
      ON CONFLICT(id) DO UPDATE SET
        first_name=excluded.first_name,
        last_name=excluded.last_name,
        email=excluded.email,
        linkedin_url=excluded.linkedin_url,
        company=excluded.company,
        title=excluded.title,
        location=excluded.location,
        investor_type=excluded.investor_type,
        stage=excluded.stage,
        source=excluded.source,
        is_accredited=excluded.is_accredited,
        is_passive_interest=excluded.is_passive_interest,
        sector_fit=excluded.sector_fit,
        typical_check_min=excluded.typical_check_min,
        typical_check_max=excluded.typical_check_max,
        notes=excluded.notes,
        bio_snippet=excluded.bio_snippet,
        fit_score=excluded.fit_score,
        score_reasoning=excluded.score_reasoning,
        accreditation_verified=excluded.accreditation_verified,
        accreditation_method=excluded.accreditation_method,
        consented_to_contact=excluded.consented_to_contact,
        updated_at=excluded.updated_at,
        last_contacted_at=excluded.last_contacted_at`,
    )
    .bind(
      lead.id,
      lead.first_name,
      lead.last_name,
      lead.email,
      lead.linkedin_url,
      lead.company,
      lead.title,
      lead.location,
      lead.investor_type,
      lead.stage,
      lead.source,
      triInt(lead.is_accredited),
      triInt(lead.is_passive_interest),
      triInt(lead.sector_fit),
      lead.typical_check_min,
      lead.typical_check_max,
      lead.notes,
      lead.bio_snippet,
      lead.fit_score,
      lead.score_reasoning,
      lead.accreditation_verified ? 1 : 0,
      lead.accreditation_method,
      lead.consented_to_contact ? 1 : 0,
      lead.created_at,
      lead.updated_at,
      lead.last_contacted_at,
    )
    .run();
}

export async function getLead(db: D1Database, id: string): Promise<Lead | null> {
  const row = await db.prepare(`SELECT * FROM leads WHERE id = ?`).bind(id).first<Row>();
  return row ? rowToLead(row) : null;
}

export async function listLeads(
  db: D1Database,
  opts: { stage?: PipelineStage; minScore?: number; limit?: number } = {},
): Promise<Lead[]> {
  const where: string[] = [];
  const params: unknown[] = [];
  if (opts.stage) {
    where.push("stage = ?");
    params.push(opts.stage);
  }
  if (opts.minScore !== undefined) {
    where.push("fit_score >= ?");
    params.push(opts.minScore);
  }
  const sql =
    `SELECT * FROM leads` +
    (where.length ? ` WHERE ${where.join(" AND ")}` : "") +
    ` ORDER BY fit_score DESC NULLS LAST, updated_at DESC` +
    (opts.limit ? ` LIMIT ${Math.max(1, Math.floor(opts.limit))}` : "");
  const res = await db.prepare(sql).bind(...params).all<Row>();
  return (res.results || []).map(rowToLead);
}

export async function deleteLead(db: D1Database, id: string): Promise<boolean> {
  const res = await db.prepare(`DELETE FROM leads WHERE id = ?`).bind(id).run();
  return (res.meta?.changes ?? 0) > 0;
}

export async function addInteraction(
  db: D1Database,
  i: Interaction,
): Promise<void> {
  await db
    .prepare(
      `INSERT INTO interactions (
        id, lead_id, channel, direction, subject, body, template_name,
        stage_before, stage_after, sent_at, reviewed_by_human, compliance_notes
      ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)`,
    )
    .bind(
      i.id,
      i.lead_id,
      i.channel,
      i.direction,
      i.subject,
      i.body,
      i.template_name,
      i.stage_before,
      i.stage_after,
      i.sent_at,
      i.reviewed_by_human ? 1 : 0,
      i.compliance_notes,
    )
    .run();
}

export async function listInteractions(
  db: D1Database,
  leadId?: string,
  limit = 200,
): Promise<Interaction[]> {
  const sql = leadId
    ? `SELECT * FROM interactions WHERE lead_id = ? ORDER BY sent_at DESC LIMIT ?`
    : `SELECT * FROM interactions ORDER BY sent_at DESC LIMIT ?`;
  const stmt = leadId
    ? db.prepare(sql).bind(leadId, limit)
    : db.prepare(sql).bind(limit);
  const res = await stmt.all<Row>();
  return (res.results || []).map(rowToInteraction);
}

export async function stageCounts(
  db: D1Database,
): Promise<Record<string, number>> {
  const res = await db
    .prepare(`SELECT stage, COUNT(*) AS n FROM leads GROUP BY stage`)
    .all<Row>();
  const out: Record<string, number> = {};
  for (const r of res.results || []) {
    out[r.stage as string] = Number(r.n);
  }
  return out;
}

export async function outreachStats(
  db: D1Database,
): Promise<{
  total_outreach: number;
  approved_outreach: number;
  inbound_replies: number;
}> {
  const total = await db
    .prepare(`SELECT COUNT(*) AS n FROM interactions WHERE direction = 'outbound'`)
    .first<Row>();
  const approved = await db
    .prepare(
      `SELECT COUNT(*) AS n FROM interactions WHERE direction = 'outbound' AND reviewed_by_human = 1`,
    )
    .first<Row>();
  const inbound = await db
    .prepare(`SELECT COUNT(*) AS n FROM interactions WHERE direction = 'inbound'`)
    .first<Row>();
  return {
    total_outreach: Number(total?.n ?? 0),
    approved_outreach: Number(approved?.n ?? 0),
    inbound_replies: Number(inbound?.n ?? 0),
  };
}

export async function queueDraft(
  db: D1Database,
  args: Omit<Draft, "id" | "created_at" | "reviewed_at" | "status">,
): Promise<Draft> {
  const draft: Draft = {
    id: uuid(),
    created_at: nowIso(),
    reviewed_at: null,
    status: "pending",
    ...args,
  };
  await db
    .prepare(
      `INSERT INTO draft_queue (
        id, lead_id, template_name, channel, subject, body, compliance_flag,
        status, created_at, reviewed_at
      ) VALUES (?,?,?,?,?,?,?,?,?,?)`,
    )
    .bind(
      draft.id,
      draft.lead_id,
      draft.template_name,
      draft.channel,
      draft.subject,
      draft.body,
      draft.compliance_flag,
      draft.status,
      draft.created_at,
      draft.reviewed_at,
    )
    .run();
  return draft;
}

export async function listDrafts(
  db: D1Database,
  status?: Draft["status"],
): Promise<Draft[]> {
  const sql = status
    ? `SELECT * FROM draft_queue WHERE status = ? ORDER BY created_at DESC`
    : `SELECT * FROM draft_queue ORDER BY created_at DESC`;
  const stmt = status ? db.prepare(sql).bind(status) : db.prepare(sql);
  const res = await stmt.all<Row>();
  return (res.results || []).map(rowToDraft);
}

export async function getDraft(
  db: D1Database,
  id: string,
): Promise<Draft | null> {
  const row = await db
    .prepare(`SELECT * FROM draft_queue WHERE id = ?`)
    .bind(id)
    .first<Row>();
  return row ? rowToDraft(row) : null;
}

export async function updateDraftStatus(
  db: D1Database,
  id: string,
  status: Draft["status"],
): Promise<void> {
  await db
    .prepare(`UPDATE draft_queue SET status = ?, reviewed_at = ? WHERE id = ?`)
    .bind(status, nowIso(), id)
    .run();
}

export async function appendAudit(
  db: D1Database,
  eventType: string,
  summary: string,
  details: Record<string, unknown> = {},
): Promise<AuditLogEntry> {
  const entry: AuditLogEntry = {
    id: uuid(),
    event_type: eventType,
    summary,
    details: JSON.stringify(details),
    created_at: nowIso(),
  };
  await db
    .prepare(
      `INSERT INTO audit_log (id, event_type, summary, details, created_at)
       VALUES (?,?,?,?,?)`,
    )
    .bind(entry.id, entry.event_type, entry.summary, entry.details, entry.created_at)
    .run();
  return entry;
}

export async function listAudit(
  db: D1Database,
  limit = 200,
): Promise<AuditLogEntry[]> {
  const res = await db
    .prepare(`SELECT * FROM audit_log ORDER BY created_at DESC LIMIT ?`)
    .bind(limit)
    .all<Row>();
  return (res.results || []).map((row) => ({
    id: row.id as string,
    event_type: row.event_type as string,
    summary: row.summary as string,
    details: (row.details as string) ?? "",
    created_at: row.created_at as string,
  }));
}
