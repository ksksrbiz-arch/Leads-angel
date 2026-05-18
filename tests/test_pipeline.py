"""Tests for leads_angel.database and leads_angel.pipeline"""

import pytest
from datetime import datetime, timedelta, timezone

from leads_angel.database import Database
from leads_angel.models import Interaction, Lead, OutreachChannel, PipelineStage
from leads_angel.pipeline import Pipeline


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def db() -> Database:
    return Database()  # in-memory SQLite


@pytest.fixture
def pipeline() -> Pipeline:
    return Pipeline(db=Database())


def _make_lead(**kwargs) -> Lead:
    defaults = dict(
        first_name="Test",
        last_name="Investor",
        source="OEN",
        is_accredited=True,
        consented_to_contact=True,
    )
    defaults.update(kwargs)
    return Lead(**defaults)


# ---------------------------------------------------------------------------
# Database tests
# ---------------------------------------------------------------------------


def test_upsert_and_get_lead(db):
    lead = _make_lead(email="test@example.com")
    db.upsert_lead(lead)

    fetched = db.get_lead(lead.id)
    assert fetched is not None
    assert fetched.email == "test@example.com"
    assert fetched.first_name == "Test"


def test_upsert_updates_existing_lead(db):
    lead = _make_lead()
    db.upsert_lead(lead)
    lead.email = "updated@example.com"
    db.upsert_lead(lead)

    fetched = db.get_lead(lead.id)
    assert fetched.email == "updated@example.com"


def test_list_leads_empty(db):
    assert db.list_leads() == []


def test_list_leads_returns_all(db):
    for i in range(5):
        db.upsert_lead(_make_lead(first_name=f"Lead{i}"))
    assert len(db.list_leads()) == 5


def test_list_leads_filter_by_stage(db):
    lead_seed = _make_lead(first_name="SeedLead")
    lead_seed.stage = PipelineStage.SEED
    lead_qual = _make_lead(first_name="QualLead")
    lead_qual.stage = PipelineStage.QUALIFIED
    db.upsert_lead(lead_seed)
    db.upsert_lead(lead_qual)

    seeds = db.list_leads(stage=PipelineStage.SEED)
    assert len(seeds) == 1
    assert seeds[0].first_name == "SeedLead"


def test_list_leads_filter_by_score(db):
    high = _make_lead(first_name="High")
    high.fit_score = 8.5
    low = _make_lead(first_name="Low")
    low.fit_score = 3.0
    db.upsert_lead(high)
    db.upsert_lead(low)

    result = db.list_leads(min_score=7.0)
    assert len(result) == 1
    assert result[0].first_name == "High"


def test_delete_lead(db):
    lead = _make_lead()
    db.upsert_lead(lead)
    db.delete_lead(lead.id)
    assert db.get_lead(lead.id) is None


def test_add_and_list_interactions(db):
    lead = _make_lead()
    db.upsert_lead(lead)

    interaction = Interaction(
        lead_id=lead.id,
        channel=OutreachChannel.EMAIL,
        direction="outbound",
        subject="Hello",
        body="Test",
        reviewed_by_human=True,
    )
    db.add_interaction(interaction)

    interactions = db.list_interactions(lead.id)
    assert len(interactions) == 1
    assert interactions[0].subject == "Hello"
    assert interactions[0].reviewed_by_human is True


def test_stage_counts(db):
    for _ in range(3):
        l = _make_lead()
        l.stage = PipelineStage.SEED
        db.upsert_lead(l)
    l2 = _make_lead()
    l2.stage = PipelineStage.QUALIFIED
    db.upsert_lead(l2)

    counts = db.stage_counts()
    assert counts.get(PipelineStage.SEED.value, 0) == 3
    assert counts.get(PipelineStage.QUALIFIED.value, 0) == 1


def test_outreach_stats(db):
    lead = _make_lead()
    db.upsert_lead(lead)

    db.add_interaction(Interaction(lead_id=lead.id, direction="outbound"))
    db.add_interaction(Interaction(lead_id=lead.id, direction="outbound"))
    db.add_interaction(Interaction(lead_id=lead.id, direction="inbound"))

    stats = db.outreach_stats()
    assert stats["total_sent"] == 2
    assert stats["total_replies"] == 1
    assert stats["reply_rate_pct"] == 50.0


# ---------------------------------------------------------------------------
# Pipeline tests
# ---------------------------------------------------------------------------


def test_pipeline_add_and_get_lead(pipeline):
    lead = _make_lead()
    pipeline.add_lead(lead)
    fetched = pipeline.get_lead(lead.id)
    assert fetched is not None
    assert fetched.fit_score is not None  # auto-scored


def test_pipeline_advance_stage(pipeline):
    lead = _make_lead()
    pipeline.add_lead(lead)
    updated = pipeline.advance_stage(lead.id, PipelineStage.QUALIFIED, notes="Good fit")
    assert updated.stage == PipelineStage.QUALIFIED

    # Verify interaction was logged
    interactions = pipeline.db.list_interactions(lead.id)
    assert any(i.stage_after == PipelineStage.QUALIFIED for i in interactions)


def test_pipeline_log_outreach_advances_seed_to_outreach_sent(pipeline):
    lead = _make_lead()
    pipeline.add_lead(lead)

    pipeline.log_outreach(
        lead_id=lead.id,
        subject="Test subject",
        body="Test body",
        template_name="cold_email",
        channel=OutreachChannel.EMAIL,
        reviewed_by_human=True,
    )
    updated = pipeline.get_lead(lead.id)
    assert updated.stage == PipelineStage.OUTREACH_SENT


def test_pipeline_log_reply_advances_to_engaged(pipeline):
    lead = _make_lead()
    pipeline.add_lead(lead)
    pipeline.advance_stage(lead.id, PipelineStage.OUTREACH_SENT)

    result = pipeline.log_reply(lead.id, body="I'm interested!")
    assert result.stage == PipelineStage.ENGAGED


def test_pipeline_leads_due_follow_up(pipeline):
    lead = _make_lead()
    pipeline.add_lead(lead)
    pipeline.advance_stage(lead.id, PipelineStage.OUTREACH_SENT)

    # Force last_contacted_at to be in the past
    lead2 = pipeline.get_lead(lead.id)
    lead2.last_contacted_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=10)
    pipeline.update_lead(lead2)

    overdue = pipeline.leads_due_follow_up(days_since_contact=7)
    assert any(l.id == lead.id for l in overdue)


def test_pipeline_leads_not_overdue_if_recent(pipeline):
    lead = _make_lead()
    pipeline.add_lead(lead)
    pipeline.advance_stage(lead.id, PipelineStage.OUTREACH_SENT)

    lead2 = pipeline.get_lead(lead.id)
    lead2.last_contacted_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=2)
    pipeline.update_lead(lead2)

    overdue = pipeline.leads_due_follow_up(days_since_contact=7)
    assert not any(l.id == lead.id for l in overdue)


def test_pipeline_summary_stats(pipeline):
    for _ in range(3):
        pipeline.add_lead(_make_lead())
    stats = pipeline.summary_stats()
    assert stats["total_leads"] == 3
    assert "stage_breakdown" in stats
