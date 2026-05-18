"""
Qualifier Agent — applies scoring and makes a go/no-go recommendation.

This agent wraps the scorer module and adds a decision layer: it classifies
each lead as HIGH / MEDIUM / LOW / DISQUALIFY based on configurable
thresholds and mandatory gates.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import List, Optional

from leads_angel.models import Lead, PipelineStage
from leads_angel.scorer import ScoringResult, score_lead


class Recommendation(str, Enum):
    HIGH = "high"          # Score ≥ 7.5 → prioritise immediately
    MEDIUM = "medium"      # 5.0 ≤ score < 7.5 → warm up / nurture
    LOW = "low"            # 2.5 ≤ score < 5.0 → keep in cold pool
    DISQUALIFY = "disqualify"  # < 2.5 OR hard disqualifier hit


@dataclass
class QualificationResult:
    lead_id: str
    score: float
    recommendation: Recommendation
    reasons: List[str]
    hard_disqualifiers: List[str]
    suggested_stage: PipelineStage


# Thresholds
THRESHOLD_HIGH = 7.5
THRESHOLD_MEDIUM = 5.0
THRESHOLD_LOW = 2.5

# Hard disqualifiers — these override the score
HARD_DISQUALIFIERS = [
    ("is_accredited", False, "Lead is explicitly non-accredited"),
    ("consented_to_contact", False, "Lead has not consented to contact"),
]


class QualifierAgent:
    """Score and classify a lead.

    Usage::

        agent = QualifierAgent()
        result = agent.run(lead)
        print(result.recommendation, result.suggested_stage)
    """

    def run(self, lead: Lead) -> QualificationResult:
        scoring: ScoringResult = score_lead(lead)

        hard_disqs: List[str] = []
        for attr, bad_value, message in HARD_DISQUALIFIERS:
            actual = getattr(lead, attr, None)
            if actual == bad_value:
                hard_disqs.append(message)

        if hard_disqs:
            rec = Recommendation.DISQUALIFY
            stage = PipelineStage.DISQUALIFIED
        elif scoring.score >= THRESHOLD_HIGH:
            rec = Recommendation.HIGH
            stage = PipelineStage.QUALIFIED
        elif scoring.score >= THRESHOLD_MEDIUM:
            rec = Recommendation.MEDIUM
            stage = PipelineStage.QUALIFIED
        elif scoring.score >= THRESHOLD_LOW:
            rec = Recommendation.LOW
            stage = PipelineStage.RESEARCHED
        else:
            rec = Recommendation.DISQUALIFY
            stage = PipelineStage.DISQUALIFIED

        return QualificationResult(
            lead_id=lead.id,
            score=scoring.score,
            recommendation=rec,
            reasons=scoring.reasoning,
            hard_disqualifiers=hard_disqs,
            suggested_stage=stage,
        )
