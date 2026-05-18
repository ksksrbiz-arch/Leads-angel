"""Tests for the multi-agent subsystem"""

import pytest
from leads_angel.database import Database
from leads_angel.models import InvestorType, Lead, PipelineStage
from leads_angel.pipeline import Pipeline
from leads_angel.agents.researcher import ResearcherAgent
from leads_angel.agents.qualifier import QualifierAgent, Recommendation
from leads_angel.agents.scheduler import SchedulerAgent
from datetime import datetime, timedelta, timezone


def _make_lead(**kwargs) -> Lead:
    defaults = dict(
        first_name="Test",
        last_name="Investor",
        source="OEN",
        consented_to_contact=True,
    )
    defaults.update(kwargs)
    return Lead(**defaults)


# ---------------------------------------------------------------------------
# ResearcherAgent
# ---------------------------------------------------------------------------


def test_researcher_enriches_bio():
    agent = ResearcherAgent()
    lead = Lead(first_name="Bob")
    result = agent.run(lead, raw_profile_text="Angel investor in Oregon agtech startups.")
    assert result.lead.bio_snippet != ""
    assert result.lead.fit_score is not None


def test_researcher_detects_sector_keywords():
    agent = ResearcherAgent()
    lead = Lead()
    result = agent.run(lead, raw_profile_text="Passionate about agtech and drone automation in Oregon.")
    assert len(result.sector_keywords_found) > 0
    assert result.lead.sector_fit is True


def test_researcher_detects_passive_keywords():
    agent = ResearcherAgent()
    lead = Lead()
    result = agent.run(lead, raw_profile_text="Silent investor looking for passive equity opportunities.")
    assert len(result.passive_keywords_found) > 0
    assert result.lead.is_passive_interest is True


def test_researcher_does_not_overwrite_explicit_flags():
    agent = ResearcherAgent()
    lead = Lead(sector_fit=False)  # explicitly false
    result = agent.run(lead, raw_profile_text="Loves agtech and Oregon.")
    # Should not override the explicit False
    assert result.lead.sector_fit is False


def test_researcher_infers_investor_type_from_title():
    agent = ResearcherAgent()
    lead = Lead(title="Angel Investor")
    agent.run(lead)
    assert lead.investor_type == InvestorType.ANGEL


def test_researcher_confidence_scales_with_data():
    agent = ResearcherAgent()
    lean_lead = Lead()  # minimal data
    rich_lead = Lead(
        email="x@x.com", linkedin_url="http://li", company="X",
        title="Partner", bio_snippet="...", location="Portland"
    )
    r_lean = agent.run(lean_lead)
    r_rich = agent.run(rich_lead)
    assert r_rich.enrichment_confidence > r_lean.enrichment_confidence


# ---------------------------------------------------------------------------
# QualifierAgent
# ---------------------------------------------------------------------------


def test_qualifier_high_recommendation():
    lead = _make_lead(
        is_accredited=True,
        is_passive_interest=True,
        sector_fit=True,
        typical_check_min=50_000,
        typical_check_max=150_000,
        bio_snippet="Angel investor in Oregon agtech.",
    )
    from leads_angel.scorer import apply_score
    apply_score(lead)
    result = QualifierAgent().run(lead)
    assert result.recommendation in (Recommendation.HIGH, Recommendation.MEDIUM)


def test_qualifier_disqualifies_non_accredited():
    lead = _make_lead(is_accredited=False)
    result = QualifierAgent().run(lead)
    assert result.recommendation == Recommendation.DISQUALIFY
    assert result.hard_disqualifiers


def test_qualifier_disqualifies_no_consent():
    lead = _make_lead(consented_to_contact=False)
    result = QualifierAgent().run(lead)
    assert result.recommendation == Recommendation.DISQUALIFY


def test_qualifier_returns_suggested_stage():
    lead = _make_lead(is_accredited=True, sector_fit=True, is_passive_interest=True)
    from leads_angel.scorer import apply_score
    apply_score(lead)
    result = QualifierAgent().run(lead)
    assert result.suggested_stage in list(PipelineStage)


# ---------------------------------------------------------------------------
# SchedulerAgent
# ---------------------------------------------------------------------------


def test_scheduler_returns_overdue_leads():
    pipeline = Pipeline(db=Database())
    lead = _make_lead()
    pipeline.add_lead(lead)
    pipeline.advance_stage(lead.id, PipelineStage.OUTREACH_SENT)

    # Age the last_contacted_at
    l = pipeline.get_lead(lead.id)
    l.last_contacted_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=10)
    pipeline.update_lead(l)

    tasks = SchedulerAgent(pipeline).run(days_threshold=7)
    assert any(t.lead.id == lead.id for t in tasks)


def test_scheduler_excludes_recent_contact():
    pipeline = Pipeline(db=Database())
    lead = _make_lead()
    pipeline.add_lead(lead)
    pipeline.advance_stage(lead.id, PipelineStage.OUTREACH_SENT)

    l = pipeline.get_lead(lead.id)
    l.last_contacted_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=2)
    pipeline.update_lead(l)

    tasks = SchedulerAgent(pipeline).run(days_threshold=7)
    assert not any(t.lead.id == lead.id for t in tasks)


def test_scheduler_high_score_gets_high_priority():
    pipeline = Pipeline(db=Database())
    lead = _make_lead()
    pipeline.add_lead(lead)
    pipeline.advance_stage(lead.id, PipelineStage.OUTREACH_SENT)

    l = pipeline.get_lead(lead.id)
    l.fit_score = 9.0
    l.last_contacted_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=10)
    pipeline.update_lead(l)

    tasks = SchedulerAgent(pipeline).run(days_threshold=7)
    matching = [t for t in tasks if t.lead.id == lead.id]
    assert matching[0].priority == "high"
