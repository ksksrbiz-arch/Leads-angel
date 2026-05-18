"""Tests for leads_angel.models"""

import pytest
from leads_angel.models import (
    InvestorType,
    Lead,
    Interaction,
    OutreachChannel,
    PipelineStage,
)


def test_lead_defaults():
    lead = Lead()
    assert lead.stage == PipelineStage.SEED
    assert lead.investor_type == InvestorType.UNKNOWN
    assert lead.fit_score is None
    assert lead.id  # UUID generated


def test_lead_full_name():
    lead = Lead(first_name="Jane", last_name="Doe")
    assert lead.full_name == "Jane Doe"


def test_lead_full_name_only_first():
    lead = Lead(first_name="Jane")
    assert lead.full_name == "Jane"


def test_lead_to_dict_round_trip():
    lead = Lead(
        first_name="Alice",
        last_name="Smith",
        email="alice@example.com",
        source="OEN",
        is_accredited=True,
        typical_check_min=25000,
        typical_check_max=100000,
    )
    d = lead.to_dict()
    assert d["first_name"] == "Alice"
    assert d["email"] == "alice@example.com"
    assert d["stage"] == PipelineStage.SEED.value
    assert d["investor_type"] == InvestorType.UNKNOWN.value

    restored = Lead.from_dict(d)
    assert restored.first_name == lead.first_name
    assert restored.email == lead.email
    assert restored.stage == PipelineStage.SEED
    assert restored.investor_type == InvestorType.UNKNOWN
    assert restored.is_accredited is True


def test_interaction_to_dict():
    interaction = Interaction(
        lead_id="abc-123",
        channel=OutreachChannel.EMAIL,
        direction="outbound",
        subject="Hello",
        body="Test body",
        reviewed_by_human=True,
    )
    d = interaction.to_dict()
    assert d["channel"] == "email"
    assert d["reviewed_by_human"] is True
    assert d["stage_before"] is None


def test_pipeline_stage_values():
    # Ensure all expected stages exist
    expected = {
        "seed", "researched", "qualified", "outreach_sent",
        "nurture", "engaged", "materials_sent", "meeting",
        "closing", "invested", "disqualified", "archived",
    }
    actual = {s.value for s in PipelineStage}
    assert expected == actual
