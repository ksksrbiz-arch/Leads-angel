"""Tests for leads_angel.scorer"""

import pytest
from leads_angel.models import Lead
from leads_angel.scorer import (
    MAX_SCORE,
    apply_score,
    filter_qualified,
    score_lead,
)


def _high_fit_lead() -> Lead:
    return Lead(
        first_name="High",
        last_name="Fit",
        title="Angel Investor",
        company="AgTech Ventures",
        source="OEN",
        bio_snippet="Passionate angel investor backing founders in agtech, AI automation, and Oregon startups. I prefer hands-off, passive equity.",
        is_accredited=True,
        is_passive_interest=True,
        sector_fit=True,
        typical_check_min=50_000,
        typical_check_max=150_000,
        consented_to_contact=True,
    )


def _low_fit_lead() -> Lead:
    return Lead(
        first_name="Low",
        last_name="Fit",
        source="cold",
        is_accredited=False,
        is_passive_interest=False,
        sector_fit=False,
    )


def test_high_fit_score():
    lead = _high_fit_lead()
    result = score_lead(lead)
    assert result.score >= 8.0, f"Expected ≥8, got {result.score}"


def test_low_fit_score():
    lead = _low_fit_lead()
    result = score_lead(lead)
    assert result.score <= 5.0, f"Expected ≤5, got {result.score}"


def test_score_is_clamped():
    lead = _high_fit_lead()
    result = score_lead(lead)
    assert 1.0 <= result.score <= 10.0


def test_reasoning_is_populated():
    lead = _high_fit_lead()
    result = score_lead(lead)
    assert len(result.reasoning) > 0


def test_warm_source_adds_points():
    lead_warm = Lead(source="OEN", is_accredited=None, sector_fit=None)
    lead_cold = Lead(source="random-linkedin", is_accredited=None, sector_fit=None)
    r_warm = score_lead(lead_warm)
    r_cold = score_lead(lead_cold)
    assert r_warm.score >= r_cold.score


def test_check_size_overlap():
    lead = Lead(
        source="OEN",
        typical_check_min=50_000,
        typical_check_max=100_000,
    )
    result = score_lead(lead)
    reasoning_text = " ".join(result.reasoning)
    assert "check size" in reasoning_text.lower()


def test_apply_score_mutates_lead():
    lead = _high_fit_lead()
    apply_score(lead)
    assert lead.fit_score is not None
    assert lead.score_reasoning


def test_filter_qualified():
    leads = [
        Lead(fit_score=8.0),
        Lead(fit_score=4.5),
        Lead(fit_score=7.0),
        Lead(fit_score=3.0),
        Lead(fit_score=6.0),
    ]
    result = filter_qualified(leads, min_score=6.0)
    assert len(result) == 3
    # Sorted descending
    assert result[0].fit_score == 8.0
    assert result[-1].fit_score == 6.0


def test_filter_qualified_none_scores_excluded():
    leads = [Lead(fit_score=None), Lead(fit_score=7.0)]
    result = filter_qualified(leads, min_score=6.0)
    assert len(result) == 1
    assert result[0].fit_score == 7.0


def test_max_score_constant():
    assert MAX_SCORE == 10.0
