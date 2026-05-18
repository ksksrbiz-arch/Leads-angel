"""
Data models for the Leads Angel pipeline.

All models use plain Python dataclasses so they are decoupled from any
specific ORM and can be serialised easily.  The :mod:`leads_angel.database`
module provides the SQLAlchemy mapping.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class PipelineStage(str, Enum):
    """Canonical stages in the investor pipeline."""

    SEED = "seed"                     # Raw lead, not yet qualified
    RESEARCHED = "researched"         # Background research completed
    QUALIFIED = "qualified"           # Passed qualification criteria
    OUTREACH_SENT = "outreach_sent"   # First message sent
    NURTURE = "nurture"               # Follow-up sequence active
    ENGAGED = "engaged"               # Replied / showed interest
    MATERIALS_SENT = "materials_sent" # One-pager / deck delivered
    MEETING = "meeting"               # Call or meeting scheduled
    CLOSING = "closing"               # Handoff to attorney / docs
    INVESTED = "invested"             # Committed capital
    DISQUALIFIED = "disqualified"     # Not a fit / declined
    ARCHIVED = "archived"             # No longer active


class InvestorType(str, Enum):
    """Broad category of potential investor."""

    ANGEL = "angel"
    VC_PARTNER = "vc_partner"
    FAMILY_OFFICE = "family_office"
    HIGH_NET_WORTH = "high_net_worth"
    STRATEGIC = "strategic"
    UNKNOWN = "unknown"


class OutreachChannel(str, Enum):
    """Channel used for an outreach interaction."""

    EMAIL = "email"
    LINKEDIN = "linkedin"
    PHONE = "phone"
    INTRO = "intro"
    EVENT = "event"
    INBOUND = "inbound"
    OTHER = "other"


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------


@dataclass
class Lead:
    """Represents a single potential investor.

    All monetary amounts are in USD.  ``fit_score`` is 1–10 (10 = best fit).
    """

    # Identity
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    first_name: str = ""
    last_name: str = ""
    email: Optional[str] = None
    linkedin_url: Optional[str] = None
    company: Optional[str] = None
    title: Optional[str] = None
    location: Optional[str] = None

    # Classification
    investor_type: InvestorType = InvestorType.UNKNOWN
    stage: PipelineStage = PipelineStage.SEED
    source: str = ""               # e.g. "OEN", "AngelList", "manual"

    # Qualification signals
    is_accredited: Optional[bool] = None
    is_passive_interest: Optional[bool] = None   # prefers hands-off role
    sector_fit: Optional[bool] = None            # AI / agtech / PNW
    typical_check_min: Optional[int] = None      # USD
    typical_check_max: Optional[int] = None      # USD
    notes: str = ""
    bio_snippet: str = ""                        # raw public bio text

    # Scoring
    fit_score: Optional[float] = None            # 1–10
    score_reasoning: str = ""

    # Compliance
    accreditation_verified: bool = False
    accreditation_method: str = ""               # e.g. "self-cert", "attorney-letter"
    consented_to_contact: bool = False

    # Timestamps
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    last_contacted_at: Optional[datetime] = None

    # -----------------------------------------------------------------------

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "email": self.email,
            "linkedin_url": self.linkedin_url,
            "company": self.company,
            "title": self.title,
            "location": self.location,
            "investor_type": self.investor_type.value,
            "stage": self.stage.value,
            "source": self.source,
            "is_accredited": self.is_accredited,
            "is_passive_interest": self.is_passive_interest,
            "sector_fit": self.sector_fit,
            "typical_check_min": self.typical_check_min,
            "typical_check_max": self.typical_check_max,
            "notes": self.notes,
            "bio_snippet": self.bio_snippet,
            "fit_score": self.fit_score,
            "score_reasoning": self.score_reasoning,
            "accreditation_verified": self.accreditation_verified,
            "accreditation_method": self.accreditation_method,
            "consented_to_contact": self.consented_to_contact,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "last_contacted_at": (
                self.last_contacted_at.isoformat()
                if self.last_contacted_at
                else None
            ),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Lead":
        data = dict(data)
        for key in ("investor_type",):
            if key in data and data[key] is not None:
                data[key] = InvestorType(data[key])
        if "stage" in data and data["stage"] is not None:
            data["stage"] = PipelineStage(data["stage"])
        for key in ("created_at", "updated_at", "last_contacted_at"):
            if key in data and isinstance(data[key], str):
                data[key] = datetime.fromisoformat(data[key])
        return cls(**data)


@dataclass
class Interaction:
    """Records every touchpoint with a lead for audit/compliance purposes."""

    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    lead_id: str = ""
    channel: OutreachChannel = OutreachChannel.EMAIL
    direction: str = "outbound"    # "outbound" | "inbound"
    subject: str = ""
    body: str = ""
    template_name: str = ""
    stage_before: Optional[PipelineStage] = None
    stage_after: Optional[PipelineStage] = None
    sent_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    reviewed_by_human: bool = False
    compliance_notes: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "lead_id": self.lead_id,
            "channel": self.channel.value,
            "direction": self.direction,
            "subject": self.subject,
            "body": self.body,
            "template_name": self.template_name,
            "stage_before": self.stage_before.value if self.stage_before else None,
            "stage_after": self.stage_after.value if self.stage_after else None,
            "sent_at": self.sent_at.isoformat(),
            "reviewed_by_human": self.reviewed_by_human,
            "compliance_notes": self.compliance_notes,
        }
