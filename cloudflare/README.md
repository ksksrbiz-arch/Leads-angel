# Leads Angel — Cloudflare Deployment

Browser-accessible UI dashboard + automated Workers, deployed entirely on
Cloudflare (Pages + Workers + D1). This is a TypeScript re-implementation of
the Python pipeline's core logic; the existing Python CLI and Streamlit
dashboard continue to work locally for power-use.

```
                  ┌─────────────────────────────┐
                  │ Cloudflare Pages (static)   │
                  │  pages/   index.html app.js │  ← browser dashboard
                  └──────────────┬──────────────┘
                                 │ /api/* (bearer token)
                                 ▼
                  ┌─────────────────────────────┐
                  │ leads-angel-api  (Worker)   │
                  │  api/index.ts  (Hono)       │
                  └──────────────┬──────────────┘
                                 │
                  ┌──────────────▼──────────────┐
                  │ D1: leads-angel-db          │
                  │  leads, interactions,       │
                  │  draft_queue, audit_log     │
                  └──────────────▲──────────────┘
                                 │ scheduled cron
       ┌─────────────────┬───────┴────────┬─────────────────┐
       ▼                 ▼                ▼                 ▼
 researcher.ts    qualifier.ts     followup.ts    compliance-rotate.ts
 (07:15 daily)    (every 4h)       (every 6h)     (06:00 daily)
```

## Defaults baked into this implementation

| Decision      | Value                                                              |
|---------------|--------------------------------------------------------------------|
| Auth          | Bearer token in `DASHBOARD_BEARER_TOKEN` Worker secret             |
| LLM           | None — rule-based scoring/enrichment only (hook points documented) |
| Email sending | **Never auto-sent**; drafts are queued for human review            |
| Storage       | Cloudflare D1                                                      |

---

## One-time setup (5 minutes)

### 1. Install wrangler & dependencies

```bash
cd cloudflare
npm install
npx wrangler login
```

### 2. Create the D1 database

```bash
npx wrangler d1 create leads-angel-db
```

Wrangler prints a `database_id`. Copy it into **all five** wrangler configs:

- `wrangler.toml`
- `wrangler.researcher.toml`
- `wrangler.qualifier.toml`
- `wrangler.followup.toml`
- `wrangler.compliance.toml`

(Replace every `REPLACE_WITH_YOUR_D1_DATABASE_ID`.)

### 3. Apply the schema

```bash
npm run db:init:remote   # applies cloudflare/schema.sql to your D1
```

### 4. Set the dashboard token (used by every Worker)

Generate a long random token, then store it as a secret on each worker:

```bash
TOKEN=$(openssl rand -hex 32)
echo "$TOKEN" | npx wrangler secret put DASHBOARD_BEARER_TOKEN --config wrangler.toml
# (the cron workers don't need the token — they only touch D1 directly)
```

Save `$TOKEN` somewhere safe — you'll paste it into the dashboard once.

### 5. Deploy

```bash
npm run deploy:all
```

That deploys:

- `leads-angel-api`     → your API Worker (URL printed by wrangler)
- `leads-angel-researcher`, `…-qualifier`, `…-followup`, `…-compliance` (cron)
- `leads-angel-dashboard` → Cloudflare Pages

### 6. Connect the dashboard

Open the Pages URL printed by `wrangler pages deploy`. Click **⚙ API** in the
top-right, paste:

- **API base URL** — the `*.workers.dev` URL of `leads-angel-api`
- **Bearer token** — the `$TOKEN` from step 4

Click **Save & connect**. You're in.

---

## Automated deployment via GitHub Actions

A workflow lives at `.github/workflows/cloudflare-deploy.yml`. To enable
push-to-deploy, add two secrets to the repo:

| Secret                  | How to obtain                                                         |
|-------------------------|-----------------------------------------------------------------------|
| `CLOUDFLARE_API_TOKEN`  | Cloudflare → My Profile → API Tokens → *Edit Cloudflare Workers* template |
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare dashboard → any zone → right sidebar                       |

Pushes to `main` that touch `cloudflare/**` will deploy all five Workers +
Pages.

---

## REST API reference

All `/api/*` routes require `Authorization: Bearer $DASHBOARD_BEARER_TOKEN`.

| Method | Path                          | Description                                |
|--------|-------------------------------|--------------------------------------------|
| GET    | `/api/meta`                   | Stage enum + template names                |
| GET    | `/api/leads?stage=&min_score=`| List leads (filtered, sorted by score)     |
| POST   | `/api/leads`                  | Create lead (auto-scores if unscored)      |
| GET    | `/api/leads/:id`              | Get one lead                               |
| PUT    | `/api/leads/:id`              | Update lead                                |
| DELETE | `/api/leads/:id`              | Delete lead                                |
| POST   | `/api/leads/:id/score`        | Re-score                                   |
| POST   | `/api/leads/:id/advance`      | Body: `{stage, notes}` — advances stage    |
| POST   | `/api/score`                  | Preview score without persisting           |
| POST   | `/api/leads/:id/draft`        | Body: `{template, channel, queue}`         |
| GET    | `/api/drafts?status=pending`  | List queued drafts                         |
| POST   | `/api/drafts/:id/approve`     | Log as reviewed outbound interaction       |
| POST   | `/api/drafts/:id/dismiss`     | Discard draft                              |
| GET    | `/api/interactions?lead_id=`  | List interactions                          |
| GET    | `/api/followups?days=7`       | Leads due for follow-up                    |
| GET    | `/api/stats`                  | Pipeline summary                           |
| GET    | `/api/compliance?limit=200`   | Audit log                                  |

---

## Scheduled Workers

| Worker        | Schedule       | Behaviour                                             |
|---------------|----------------|-------------------------------------------------------|
| researcher    | `15 7 * * *`   | Enriches `seed` leads (rule-based) → `researched`     |
| qualifier     | `0 */4 * * *`  | Scores `researched`, promotes ≥6.0 → `qualified`      |
| followup      | `0 */6 * * *`  | Queues follow-up drafts for active leads (≥7 days)    |
| compliance    | `0 6 * * *`    | Appends daily digest row to `audit_log`               |

Each worker also exposes a `fetch` handler so you can trigger it manually:
`curl https://leads-angel-researcher.<sub>.workers.dev/`.

---

## Adding an LLM later

Both `workers/researcher.ts` (function `enrichLead`) and the API's
`api/outreach.ts` (`draftMessage`) are pure-functional and easy to wrap. To
add an LLM:

1. `wrangler secret put OPENAI_API_KEY` (or Anthropic, etc.).
2. Add the binding to `wrangler.researcher.toml` and to the relevant API
   route in `api/index.ts`.
3. Call your provider inside `enrichLead` or after `draftMessage`, persist the
   result.

The shape of the existing rule-based output is the contract — replace the
rule-based body without changing call sites.

---

## Local dev

```bash
cd cloudflare
npm install
npx wrangler dev          # runs the API Worker against a local D1
npx wrangler pages dev pages   # serves the dashboard locally
npm test                  # vitest unit tests for scorer / outreach ports
```

---

## Keeping the Python implementation in sync

The TS scorer (`api/scorer.ts`) is a line-for-line port of
`leads_angel/scorer.py`. If you change weights or keywords in one, mirror
them in the other. The Vitest suite in `tests/` covers the high-signal
cases; the Python test suite (`pytest tests/`) covers the same logic on the
Python side.
