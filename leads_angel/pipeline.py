"""
Pipeline management — stage transitions, analytics, and human-review gates.

The :class:`Pipeline` class is the central orchestrator.  It wraps the
:class:`~leads_angel.database.Database` and enforces the following rules:

* **Every stage transition is logged** as an Interaction for audit purposes.
* **Outreach drafts must be explicitly approved** (``reviewed_by_human=True``)
  before the interaction is stored with compliance_notes "approved".
* Analytics helpers return summary dicts suitable for display in the
  Streamlit dashboard.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from leads_angel.database import Database
from leads_angel.models import Interaction, Lead, OutreachChannel, PipelineStage
from leads_angel.scorer import apply_score, filter_qualified


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------


class Pipeline:
    """High-level workflow controller for the investor pipeline."""

    def __init__(self, db: Optional[Database] = None, db_url: str = "sqlite:///pipeline.db") -> None:
        self.db = db if db is not None else Database(db_url)

    # ------------------------------------------------------------------
    # Lead management
    # ------------------------------------------------------------------

    def add_lead(self, lead: Lead, auto_score: bool = True) -> Lead:
        """Add a new lead, optionally auto-scoring it first."""
        if auto_score and lead.fit_score is None:
            apply_score(lead)
        self.db.upsert_lead(lead)
        return lead

    def get_lead(self, lead_id: str) -> Optional[Lead]:
        return self.db.get_lead(lead_id)

    def update_lead(self, lead: Lead) -> Lead:
        lead.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        self.db.upsert_lead(lead)
        return lead

    def rescore_lead(self, lead_id: str) -> Optional[Lead]:
        """Re-run scoring for an existing lead and persist the result."""
        lead = self.db.get_lead(lead_id)
        if lead is None:
            return None
        apply_score(lead)
        self.db.upsert_lead(lead)
        return lead

    def list_leads(
        self,
        stage: Optional[PipelineStage] = None,
        min_score: Optional[float] = None,
    ) -> List[Lead]:
        return self.db.list_leads(stage=stage, min_score=min_score)

    def qualified_leads(self, min_score: float = 6.0) -> List[Lead]:
        """Return leads that have been scored and meet the minimum threshold."""
        all_leads = self.db.list_leads()
        return filter_qualified(all_leads, min_score=min_score)

    # ------------------------------------------------------------------
    # Stage transitions
    # ------------------------------------------------------------------

    def advance_stage(
        self,
        lead_id: str,
        new_stage: PipelineStage,
        notes: str = "",
        channel: OutreachChannel = OutreachChannel.OTHER,
    ) -> Optional[Lead]:
        """Move a lead to a new stage and record the transition."""
        lead = self.db.get_lead(lead_id)
        if lead is None:
            return None

        old_stage = lead.stage
        lead.stage = new_stage
        lead.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

        if new_stage in (
            PipelineStage.OUTREACH_SENT,
            PipelineStage.NURTURE,
            PipelineStage.MATERIALS_SENT,
        ):
            lead.last_contacted_at = datetime.now(timezone.utc).replace(tzinfo=None)

        self.db.upsert_lead(lead)

        # Audit log
        interaction = Interaction(
            lead_id=lead_id,
            channel=channel,
            direction="outbound",
            subject=f"Stage transition: {old_stage.value} → {new_stage.value}",
            body=notes,
            template_name="",
            stage_before=old_stage,
            stage_after=new_stage,
            reviewed_by_human=False,
            compliance_notes="stage-transition",
        )
        self.db.add_interaction(interaction)
        return lead

    def log_outreach(
        self,
        lead_id: str,
        subject: str,
        body: str,
        template_name: str,
        channel: OutreachChannel,
        reviewed_by_human: bool,
        compliance_notes: str = "",
    ) -> Interaction:
        """Record an outreach interaction.

        Parameters
        ----------
        reviewed_by_human:
            Must be ``True`` for the interaction to be considered compliant.
            The compliance agent enforces this gate.
        """
        lead = self.db.get_lead(lead_id)
        old_stage = lead.stage if lead else None

        interaction = Interaction(
            lead_id=lead_id,
            channel=channel,
            direction="outbound",
            subject=subject,
            body=body,
            template_name=template_name,
            stage_before=old_stage,
            stage_after=old_stage,
            reviewed_by_human=reviewed_by_human,
            compliance_notes=compliance_notes if compliance_notes else (
                "approved" if reviewed_by_human else "pending-review"
            ),
        )
        self.db.add_interaction(interaction)

        if lead and old_stage in (PipelineStage.SEED, PipelineStage.RESEARCHED, PipelineStage.QUALIFIED):
            self.advance_stage(lead_id, PipelineStage.OUTREACH_SENT, channel=channel)

        return interaction

    def log_reply(
        self,
        lead_id: str,
        body: str,
        channel: OutreachChannel = OutreachChannel.EMAIL,
    ) -> Optional[Lead]:
        """Record an inbound reply and advance the stage to ENGAGED."""
        lead = self.db.get_lead(lead_id)
        if lead is None:
            return None

        interaction = Interaction(
            lead_id=lead_id,
            channel=channel,
            direction="inbound",
            subject="Reply received",
            body=body,
            stage_before=lead.stage,
            stage_after=PipelineStage.ENGAGED,
            reviewed_by_human=True,
            compliance_notes="inbound",
        )
        self.db.add_interaction(interaction)
        return self.advance_stage(lead_id, PipelineStage.ENGAGED, channel=channel)

    # ------------------------------------------------------------------
    # Follow-up scheduling
    # ------------------------------------------------------------------

    def leads_due_follow_up(
        self,
        days_since_contact: int = 7,
    ) -> List[Lead]:
        """Return leads in OUTREACH_SENT or NURTURE stages that have not been
        contacted for *days_since_contact* days."""
        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days_since_contact)
        active_stages = {PipelineStage.OUTREACH_SENT, PipelineStage.NURTURE}
        all_leads = self.db.list_leads()
        return [
            lead for lead in all_leads
            if lead.stage in active_stages
            and (
                lead.last_contacted_at is None
                or lead.last_contacted_at < cutoff
            )
        ]

    # ------------------------------------------------------------------
    # Analytics
    # ------------------------------------------------------------------

    def summary_stats(self) -> Dict:
        """Return a dict of pipeline-wide summary statistics."""
        stage_counts = self.db.stage_counts()
        outreach = self.db.outreach_stats()
        all_leads = self.db.list_leads()

        scored = [l for l in all_leads if l.fit_score is not None]
        avg_score = (
            round(sum(l.fit_score for l in scored) / len(scored), 2)
            if scored
            else None
        )

        return {
            "total_leads": len(all_leads),
            "stage_breakdown": stage_counts,
            "avg_fit_score": avg_score,
            **outreach,
        }
