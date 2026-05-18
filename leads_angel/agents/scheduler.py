"""
Scheduler Agent — identifies leads due for follow-up and generates queues.

The scheduler queries the pipeline for leads in OUTREACH_SENT or NURTURE
stages that haven't been contacted recently, then returns an ordered action
queue that the operator can work through.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

from leads_angel.models import Lead, PipelineStage
from leads_angel.pipeline import Pipeline


@dataclass
class FollowUpTask:
    lead: Lead
    priority: str      # "high" | "medium" | "low"
    days_since_contact: Optional[int]
    suggested_template: str
    notes: str


class SchedulerAgent:
    """Generate a prioritised follow-up queue.

    Usage::

        pipeline = Pipeline()
        agent = SchedulerAgent(pipeline)
        tasks = agent.run()
        for task in tasks:
            print(task.lead.full_name, task.priority, task.suggested_template)
    """

    def __init__(self, pipeline: Pipeline) -> None:
        self.pipeline = pipeline

    def run(self, days_threshold: int = 7) -> List[FollowUpTask]:
        """Return an ordered list of leads that need follow-up.

        Leads are prioritised by score (highest first).  Engaged leads
        that have not progressed get the highest urgency.
        """
        overdue = self.pipeline.leads_due_follow_up(days_since_contact=days_threshold)
        tasks: List[FollowUpTask] = []
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        for lead in overdue:
            days_since = None
            if lead.last_contacted_at:
                delta = now - lead.last_contacted_at
                days_since = delta.days

            priority = self._priority(lead, days_since)
            template = self._select_template(lead)
            notes = self._notes(lead, days_since)

            tasks.append(
                FollowUpTask(
                    lead=lead,
                    priority=priority,
                    days_since_contact=days_since,
                    suggested_template=template,
                    notes=notes,
                )
            )

        # Sort: engaged > outreach_sent, then by score desc
        tasks.sort(
            key=lambda t: (
                0 if t.lead.stage == PipelineStage.ENGAGED else 1,
                -(t.lead.fit_score or 0.0),
            )
        )
        return tasks

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _priority(lead: Lead, days_since: Optional[int]) -> str:
        if lead.stage == PipelineStage.ENGAGED:
            return "high"
        if days_since is not None and days_since >= 14:
            return "high"
        score = lead.fit_score or 0.0
        if score >= 7.5:
            return "high"
        if score >= 5.0:
            return "medium"
        return "low"

    @staticmethod
    def _select_template(lead: Lead) -> str:
        if lead.stage == PipelineStage.OUTREACH_SENT:
            return "follow_up_1"
        if lead.stage == PipelineStage.NURTURE:
            return "follow_up_2"
        if lead.stage == PipelineStage.ENGAGED:
            return "materials_intro"
        return "follow_up_1"

    @staticmethod
    def _notes(lead: Lead, days_since: Optional[int]) -> str:
        parts = []
        if days_since is not None:
            parts.append(f"Last contacted {days_since} day(s) ago.")
        if lead.fit_score and lead.fit_score >= 7.5:
            parts.append("High-fit lead — prioritise response.")
        if not lead.is_accredited:
            parts.append("Accreditation not yet confirmed — gather before sending materials.")
        return " ".join(parts)
