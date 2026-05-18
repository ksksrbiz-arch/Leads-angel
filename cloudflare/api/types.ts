// Shared types mirroring leads_angel/models.py.

export const PIPELINE_STAGES = [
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
] as const;
export type PipelineStage = (typeof PIPELINE_STAGES)[number];

export const INVESTOR_TYPES = [
  "angel",
  "vc_partner",
  "family_office",
  "high_net_worth",
  "strategic",
  "unknown",
] as const;
export type InvestorType = (typeof INVESTOR_TYPES)[number];

export const OUTREACH_CHANNELS = [
  "email",
  "linkedin",
  "phone",
  "intro",
  "event",
  "inbound",
  "other",
] as const;
export type OutreachChannel = (typeof OUTREACH_CHANNELS)[number];

export interface Lead {
  id: string;
  first_name: string;
  last_name: string;
  email: string | null;
  linkedin_url: string | null;
  company: string | null;
  title: string | null;
  location: string | null;
  investor_type: InvestorType;
  stage: PipelineStage;
  source: string;
  is_accredited: boolean | null;
  is_passive_interest: boolean | null;
  sector_fit: boolean | null;
  typical_check_min: number | null;
  typical_check_max: number | null;
  notes: string;
  bio_snippet: string;
  fit_score: number | null;
  score_reasoning: string;
  accreditation_verified: boolean;
  accreditation_method: string;
  consented_to_contact: boolean;
  created_at: string;
  updated_at: string;
  last_contacted_at: string | null;
}

export interface Interaction {
  id: string;
  lead_id: string;
  channel: OutreachChannel;
  direction: "outbound" | "inbound";
  subject: string;
  body: string;
  template_name: string;
  stage_before: PipelineStage | null;
  stage_after: PipelineStage | null;
  sent_at: string;
  reviewed_by_human: boolean;
  compliance_notes: string;
}

export interface Draft {
  id: string;
  lead_id: string;
  template_name: string;
  channel: OutreachChannel;
  subject: string;
  body: string;
  compliance_flag: string;
  status: "pending" | "approved" | "dismissed";
  created_at: string;
  reviewed_at: string | null;
}

export interface AuditLogEntry {
  id: string;
  event_type: string;
  summary: string;
  details: string;
  created_at: string;
}

export interface Env {
  DB: D1Database;
  DASHBOARD_BEARER_TOKEN?: string;
  APP_NAME?: string;
}

export function nowIso(): string {
  // Match Python's naive UTC isoformat output style (no trailing 'Z').
  return new Date().toISOString().replace("Z", "");
}

export function uuid(): string {
  return crypto.randomUUID();
}

export function tri(value: number | null | undefined): boolean | null {
  if (value === null || value === undefined) return null;
  return value === 1;
}

export function triInt(value: boolean | null | undefined): number | null {
  if (value === null || value === undefined) return null;
  return value ? 1 : 0;
}
