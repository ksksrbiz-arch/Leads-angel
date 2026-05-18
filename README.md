# Leads Angel — Automated Silent Investor Pipeline

Automated end-to-end pipeline for identifying, qualifying, reaching, and
nurturing accredited silent / passive investors for **1Commerce LLC**
(Reg D raise, ~10% equity).

Built with a *cathedral approach*: each layer delivers immediate value and is
independently removable.  Start simple (CLI + SQLite), scale to a full
Streamlit dashboard and multi-agent orchestration.

---

## ⚠️ Compliance Notice

> Securities laws are strict.  This system automates the *process*, not
> the *compliance*.  Before running any outreach:
>
> * Confirm with your securities attorney whether you are operating under
>   **Reg D 506(b)** (no general solicitation) or **506(c)** (general
>   solicitation permitted, strict accreditation verification required).
> * Have your attorney green-light all templates and automation boundaries.
> * File **Oregon DFR notice** + **SEC Form D** within 15 days of first sale.
> * All outreach messages require **human review** before sending — this is
>   enforced by the system.

---

## Architecture

```
leads_angel/
├── models.py          # Lead, Interaction, PipelineStage dataclasses
├── database.py        # SQLAlchemy persistence (SQLite default → Postgres-ready)
├── scorer.py          # Configurable 1–10 fit scoring engine
├── outreach.py        # Template renderer with compliance auto-check
├── pipeline.py        # Stage transitions, analytics, follow-up scheduling
├── compliance.py      # Append-only audit log + pre-send checks
├── cli.py             # Click CLI
└── agents/
    ├── researcher.py  # Lead enrichment agent
    ├── qualifier.py   # Go/no-go classification agent
    ├── drafter.py     # Personalised outreach draft agent
    └── scheduler.py   # Follow-up priority queue agent

dashboard/
└── app.py             # Streamlit web UI

templates/
├── cold_email.txt
├── follow_up_1.txt
├── follow_up_2.txt
└── materials_intro.txt

tests/
├── test_models.py
├── test_scorer.py
├── test_pipeline.py
├── test_compliance.py
├── test_outreach.py
└── test_agents.py
```

### Pipeline Stages

| Stage | Description |
|---|---|
| `seed` | Raw lead, not yet researched |
| `researched` | Background research completed |
| `qualified` | Passed qualification criteria |
| `outreach_sent` | First message sent |
| `nurture` | Follow-up sequence active |
| `engaged` | Replied / showed interest |
| `materials_sent` | One-pager / deck delivered |
| `meeting` | Call or meeting scheduled |
| `closing` | Handoff to attorney / docs |
| `invested` | Committed capital |
| `disqualified` | Not a fit / declined |
| `archived` | No longer active |

---

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Set the database URL (optional — defaults to `pipeline.db`)

```bash
export LEADS_DB_URL="sqlite:///pipeline.db"
# or for Supabase / self-hosted Postgres:
# export LEADS_DB_URL="postgresql+psycopg2://user:pass@host/dbname"
```

### 3. CLI usage

```bash
# Add a lead
python -m leads_angel.cli add-lead \
  --first-name Jane --last-name Doe \
  --email jane@example.com \
  --source OEN \
  --investor-type angel \
  --bio "Angel investor in agtech and AI automation, Oregon-based." \
  --accredited \
  --passive \
  --consented

# List all leads
python -m leads_angel.cli list-leads

# Filter by stage or score
python -m leads_angel.cli list-leads --stage qualified --min-score 6.0

# Re-score a lead
python -m leads_angel.cli score --lead-id <uuid>

# Run the qualifier agent
python -m leads_angel.cli qualify --lead-id <uuid>

# Preview a drafted outreach message (NOT sent)
python -m leads_angel.cli draft --lead-id <uuid> --template cold_email

# Advance a lead's stage
python -m leads_angel.cli advance --lead-id <uuid> --stage outreach_sent

# See leads due for follow-up (7+ days since last contact)
python -m leads_angel.cli follow-ups --days 7

# Pipeline summary statistics
python -m leads_angel.cli stats

# Compliance audit report (flagged events only)
python -m leads_angel.cli compliance-report
```

### 4. Streamlit dashboard

```bash
streamlit run dashboard/app.py
```

Open `http://localhost:8501` to access:
- 📊 **Dashboard** — stage breakdown, top leads, reply stats
- 👤 **Add Lead** — form with auto-enrichment and scoring
- 📋 **All Leads** — filterable table
- ✉️ **Draft Outreach** — template preview with compliance check
- 📅 **Follow-up Queue** — prioritised action list
- ⚖️ **Compliance** — audit log viewer + regulation reference

### 5. Cloudflare deployment (browser dashboard + automation)

For a fully hosted, browser-accessible dashboard with automated scheduled
Workers (researcher / qualifier / followup / compliance), see
[`cloudflare/README.md`](cloudflare/README.md). It deploys a static SPA to
Cloudflare Pages, a Hono-based API Worker, and four cron Workers backed by
D1 — all via `npm run deploy:all` or a GitHub Actions push-to-deploy
workflow.

---

## Scoring Criteria (1–10)

| Criterion | Max Points |
|---|---|
| Sector fit (AI / agtech / drone / PNW) | 3.0 |
| Passive / silent role preference | 2.0 |
| Accredited investor signal | 2.0 |
| Check size alignment ($25k–$250k) | 1.5 |
| Source quality (warm intro vs. cold) | 1.0 |
| Bio keyword density bonus | 0.5 |

Leads with score ≥ 7.5 → **HIGH** priority.
Leads with score ≥ 5.0 → **MEDIUM**.
Below 2.5 or with hard disqualifiers → **DISQUALIFY**.

---

## Extending with an LLM

Both `ResearcherAgent` and `DrafterAgent` expose an overridable hook:

```python
from leads_angel.agents.drafter import DrafterAgent

class LLMDrafterAgent(DrafterAgent):
    def _llm_enhance(self, body: str, lead) -> str:
        # Call OpenAI / Anthropic / Grok here
        return your_llm_client.complete(
            f"Personalise this cold email for {lead.full_name}:\n\n{body}"
        )
```

---

## Running Tests

```bash
pytest tests/ -v
```

72 tests covering models, scorer, database, pipeline, compliance, outreach,
and all four agents.

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `LEADS_DB_URL` | `sqlite:///pipeline.db` | SQLAlchemy database URL |
| `COMPLIANCE_LOG` | `compliance_audit.jsonl` | Path to compliance audit log |

---

## Roadmap

- [ ] LLM integration hooks (OpenAI / Anthropic / Grok) for bio summaries and message enhancement
- [ ] Apollo.io / Clay.com enrichment API connectors
- [ ] Email sending integration (Instantly.ai / Smartlead API)
- [ ] AngelList public profile scraper
- [ ] Cap table / subscription doc handoff workflow
- [ ] UnifyOne Master Control integration
