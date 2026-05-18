"""
Streamlit dashboard for the Leads Angel pipeline.

Run with::

    streamlit run dashboard/app.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure the project root is on sys.path so imports work when running from
# the dashboard/ directory.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st
import pandas as pd

from leads_angel.database import Database
from leads_angel.models import InvestorType, Lead, OutreachChannel, PipelineStage
from leads_angel.outreach import draft_message
from leads_angel.pipeline import Pipeline
from leads_angel.compliance import check_lead_consent, pre_send_check
from leads_angel.agents.qualifier import QualifierAgent
from leads_angel.agents.researcher import ResearcherAgent
from leads_angel.agents.scheduler import SchedulerAgent

DB_URL = os.environ.get("LEADS_DB_URL", "sqlite:///pipeline.db")

st.set_page_config(
    page_title="Leads Angel — 1Commerce LLC",
    page_icon="🌿",
    layout="wide",
)


# ---------------------------------------------------------------------------
# Shared state
# ---------------------------------------------------------------------------


@st.cache_resource
def get_pipeline() -> Pipeline:
    return Pipeline(db_url=DB_URL)


pipeline = get_pipeline()


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

st.sidebar.title("🌿 Leads Angel")
st.sidebar.caption("Silent Investor Pipeline · 1Commerce LLC")

page = st.sidebar.radio(
    "Navigate",
    ["📊 Dashboard", "👤 Add Lead", "📋 All Leads", "✉️ Draft Outreach", "📅 Follow-up Queue", "⚖️ Compliance"],
)

# ---------------------------------------------------------------------------
# Page: Dashboard
# ---------------------------------------------------------------------------

if page == "📊 Dashboard":
    st.title("📊 Pipeline Dashboard")

    stats = pipeline.summary_stats()
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Leads", stats["total_leads"])
    col2.metric("Avg Fit Score", stats["avg_fit_score"] or "—")
    col3.metric("Outreach Sent", stats["total_sent"])
    col4.metric("Reply Rate", f"{stats['reply_rate_pct']}%")

    st.subheader("Stage Breakdown")
    stage_data = stats.get("stage_breakdown", {})
    if stage_data:
        df = pd.DataFrame(
            {"Stage": list(stage_data.keys()), "Count": list(stage_data.values())}
        )
        st.bar_chart(df.set_index("Stage"))
    else:
        st.info("No leads in the pipeline yet.")

    st.subheader("Top Qualified Leads")
    top = pipeline.qualified_leads(min_score=6.0)[:10]
    if top:
        df = pd.DataFrame(
            [
                {
                    "Name": l.full_name,
                    "Company": l.company or "",
                    "Score": l.fit_score,
                    "Stage": l.stage.value,
                    "Source": l.source,
                    "Email": l.email or "",
                }
                for l in top
            ]
        )
        st.dataframe(df, use_container_width=True)
    else:
        st.info("No qualified leads yet (score ≥ 6.0).")

# ---------------------------------------------------------------------------
# Page: Add Lead
# ---------------------------------------------------------------------------

elif page == "👤 Add Lead":
    st.title("👤 Add New Lead")

    with st.form("add_lead_form"):
        col1, col2 = st.columns(2)
        first_name = col1.text_input("First Name *")
        last_name = col2.text_input("Last Name")
        email = st.text_input("Email")
        linkedin_url = st.text_input("LinkedIn URL")
        col3, col4 = st.columns(2)
        company = col3.text_input("Company")
        title = col4.text_input("Title")
        location = st.text_input("Location")
        source = st.text_input("Lead Source", value="manual")
        investor_type = st.selectbox(
            "Investor Type", [t.value for t in InvestorType]
        )
        col5, col6 = st.columns(2)
        check_min = col5.number_input("Typical Check Min ($)", min_value=0, value=None, step=5000, placeholder="e.g. 25000")
        check_max = col6.number_input("Typical Check Max ($)", min_value=0, value=None, step=5000, placeholder="e.g. 150000")
        bio_snippet = st.text_area("Bio / Profile Snippet", height=120)
        notes = st.text_area("Notes", height=80)
        is_accredited = st.selectbox(
            "Accredited?", ["Unknown", "Yes", "No"]
        )
        is_passive = st.selectbox(
            "Passive Interest?", ["Unknown", "Yes", "No"]
        )
        consented = st.checkbox("Consented to contact")
        submitted = st.form_submit_button("Add Lead")

    if submitted:
        if not first_name:
            st.error("First name is required.")
        else:
            lead = Lead(
                first_name=first_name,
                last_name=last_name,
                email=email or None,
                linkedin_url=linkedin_url or None,
                company=company or None,
                title=title or None,
                location=location or None,
                source=source,
                investor_type=InvestorType(investor_type),
                bio_snippet=bio_snippet,
                notes=notes,
                typical_check_min=int(check_min) if check_min else None,
                typical_check_max=int(check_max) if check_max else None,
                is_accredited={"Yes": True, "No": False}.get(is_accredited),
                is_passive_interest={"Yes": True, "No": False}.get(is_passive),
                consented_to_contact=consented,
            )

            # Enrich + score
            if bio_snippet:
                ResearcherAgent().run(lead, raw_profile_text=bio_snippet)
            else:
                from leads_angel.scorer import apply_score
                apply_score(lead)

            pipeline.add_lead(lead, auto_score=False)
            st.success(f"✅ Lead added: **{lead.full_name}** — Score: **{lead.fit_score}/10**")
            st.caption(f"ID: `{lead.id}`")

# ---------------------------------------------------------------------------
# Page: All Leads
# ---------------------------------------------------------------------------

elif page == "📋 All Leads":
    st.title("📋 All Leads")

    stage_filter = st.selectbox(
        "Filter by stage", ["All"] + [s.value for s in PipelineStage]
    )
    min_score_filter = st.slider("Minimum fit score", 0.0, 10.0, 0.0, 0.5)

    stage_enum = PipelineStage(stage_filter) if stage_filter != "All" else None
    leads = pipeline.list_leads(
        stage=stage_enum,
        min_score=min_score_filter if min_score_filter > 0 else None,
    )

    if leads:
        df = pd.DataFrame([
            {
                "ID": l.id[:8] + "…",
                "Name": l.full_name,
                "Company": l.company or "",
                "Stage": l.stage.value,
                "Score": l.fit_score or "—",
                "Source": l.source,
                "Email": l.email or "",
                "Accredited": l.is_accredited,
                "Consented": l.consented_to_contact,
            }
            for l in leads
        ])
        st.dataframe(df, use_container_width=True)
        st.caption(f"{len(leads)} lead(s) shown.")
    else:
        st.info("No leads match the current filters.")

# ---------------------------------------------------------------------------
# Page: Draft Outreach
# ---------------------------------------------------------------------------

elif page == "✉️ Draft Outreach":
    st.title("✉️ Draft Outreach")
    st.warning(
        "⚠️ All messages require human review before sending.  "
        "Have your attorney review templates before scaling outreach."
    )

    leads = pipeline.list_leads()
    if not leads:
        st.info("No leads in the pipeline yet.")
    else:
        lead_options = {f"{l.full_name} ({l.id[:8]}…)": l for l in leads}
        selected_label = st.selectbox("Select Lead", list(lead_options.keys()))
        lead = lead_options[selected_label]

        template_name = st.selectbox(
            "Template",
            ["cold_email", "follow_up_1", "follow_up_2", "materials_intro"],
        )
        channel = st.selectbox(
            "Channel", [c.value for c in OutreachChannel]
        )

        if st.button("Generate Draft"):
            try:
                draft = draft_message(lead, template_name, channel=OutreachChannel(channel))
                warnings = pre_send_check(draft.body, channel)
                consent_issues = check_lead_consent(lead)

                st.subheader("Draft Preview")
                st.code(draft.preview(), language=None)

                all_warnings = warnings + consent_issues
                if all_warnings:
                    st.error("⛔ Compliance issues detected — review before sending:")
                    for w in all_warnings:
                        st.write(f"• {w}")
                else:
                    st.success("✅ No automated compliance flags (human review still required).")
            except FileNotFoundError as exc:
                st.error(str(exc))

# ---------------------------------------------------------------------------
# Page: Follow-up Queue
# ---------------------------------------------------------------------------

elif page == "📅 Follow-up Queue":
    st.title("📅 Follow-up Queue")

    days = st.number_input("Days since last contact threshold", min_value=1, value=7)
    tasks = SchedulerAgent(pipeline).run(days_threshold=int(days))

    if not tasks:
        st.success("🎉 No leads currently overdue for follow-up.")
    else:
        for task in tasks:
            priority_color = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(task.priority, "⚪")
            with st.expander(
                f"{priority_color} {task.lead.full_name} — {task.lead.stage.value} "
                f"(Score: {task.lead.fit_score or '—'})"
            ):
                st.write(f"**Days since contact:** {task.days_since_contact or 'N/A'}")
                st.write(f"**Suggested template:** `{task.suggested_template}`")
                st.write(f"**Notes:** {task.notes}")
                st.write(f"**Email:** {task.lead.email or '—'}")

# ---------------------------------------------------------------------------
# Page: Compliance
# ---------------------------------------------------------------------------

elif page == "⚖️ Compliance":
    st.title("⚖️ Compliance Audit")
    st.info(
        "This panel summarises the automated compliance audit log.  "
        "Consult your securities attorney before running outreach at scale."
    )

    from leads_angel.compliance import ComplianceLogger

    log_path = os.environ.get("COMPLIANCE_LOG", "compliance_audit.jsonl")
    logger = ComplianceLogger(log_path=log_path)

    show_all = st.toggle("Show all events (not just flagged)", value=False)
    events = logger.read_events() if show_all else logger.flagged_events()

    if not events:
        st.success("✅ No compliance events to display.")
    else:
        df = pd.DataFrame([e.to_dict() for e in events])
        st.dataframe(df, use_container_width=True)
        st.caption(f"{len(events)} event(s) shown.")

    st.subheader("Regulation Reminder")
    st.markdown("""
| Rule | Key Constraint |
|---|---|
| **Reg D 506(b)** | No general solicitation. Outreach limited to pre-existing relationships. |
| **Reg D 506(c)** | General solicitation allowed, but **all** investors must be verified accredited. |
| **Oregon DFR** | File a notice with Oregon DFR within 15 days of first sale. |
| **SEC Form D** | Must be filed within 15 days of first sale. |
    """)
