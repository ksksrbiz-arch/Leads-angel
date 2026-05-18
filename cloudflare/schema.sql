-- Leads Angel D1 schema. Mirrors leads_angel/models.py + database.py.
-- Apply with: wrangler d1 execute leads-angel-db --file=./schema.sql

CREATE TABLE IF NOT EXISTS leads (
    id TEXT PRIMARY KEY,
    first_name TEXT NOT NULL DEFAULT '',
    last_name TEXT NOT NULL DEFAULT '',
    email TEXT,
    linkedin_url TEXT,
    company TEXT,
    title TEXT,
    location TEXT,
    investor_type TEXT NOT NULL DEFAULT 'unknown',
    stage TEXT NOT NULL DEFAULT 'seed',
    source TEXT NOT NULL DEFAULT '',
    is_accredited INTEGER,            -- 0/1/NULL (tri-state)
    is_passive_interest INTEGER,      -- 0/1/NULL
    sector_fit INTEGER,               -- 0/1/NULL
    typical_check_min INTEGER,
    typical_check_max INTEGER,
    notes TEXT NOT NULL DEFAULT '',
    bio_snippet TEXT NOT NULL DEFAULT '',
    fit_score REAL,
    score_reasoning TEXT NOT NULL DEFAULT '',
    accreditation_verified INTEGER NOT NULL DEFAULT 0,
    accreditation_method TEXT NOT NULL DEFAULT '',
    consented_to_contact INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_contacted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_leads_stage ON leads(stage);
CREATE INDEX IF NOT EXISTS idx_leads_fit_score ON leads(fit_score);
CREATE INDEX IF NOT EXISTS idx_leads_last_contacted_at ON leads(last_contacted_at);

CREATE TABLE IF NOT EXISTS interactions (
    id TEXT PRIMARY KEY,
    lead_id TEXT NOT NULL,
    channel TEXT NOT NULL DEFAULT 'email',
    direction TEXT NOT NULL DEFAULT 'outbound',
    subject TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    template_name TEXT NOT NULL DEFAULT '',
    stage_before TEXT,
    stage_after TEXT,
    sent_at TEXT NOT NULL,
    reviewed_by_human INTEGER NOT NULL DEFAULT 0,
    compliance_notes TEXT NOT NULL DEFAULT '',
    FOREIGN KEY (lead_id) REFERENCES leads(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_interactions_lead_id ON interactions(lead_id);
CREATE INDEX IF NOT EXISTS idx_interactions_sent_at ON interactions(sent_at);

-- Drafts queued by automation Workers, awaiting human review before send.
-- Never auto-sent; the dashboard exposes an "approve & log" action.
CREATE TABLE IF NOT EXISTS draft_queue (
    id TEXT PRIMARY KEY,
    lead_id TEXT NOT NULL,
    template_name TEXT NOT NULL,
    channel TEXT NOT NULL DEFAULT 'email',
    subject TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL DEFAULT '',
    compliance_flag TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',   -- pending | approved | dismissed
    created_at TEXT NOT NULL,
    reviewed_at TEXT,
    FOREIGN KEY (lead_id) REFERENCES leads(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_draft_queue_status ON draft_queue(status);
CREATE INDEX IF NOT EXISTS idx_draft_queue_lead_id ON draft_queue(lead_id);

-- Append-only audit log for scheduled-worker runs and compliance events.
CREATE TABLE IF NOT EXISTS audit_log (
    id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    details TEXT NOT NULL DEFAULT '',         -- JSON blob
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_log_created_at ON audit_log(created_at);
CREATE INDEX IF NOT EXISTS idx_audit_log_event_type ON audit_log(event_type);
