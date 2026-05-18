"""
Drafter Agent — generates personalised outreach messages from templates.

The drafter renders a template for a given stage and returns a DraftMessage
that MUST be reviewed by a human before sending.  An LLM enhancement hook
(``_llm_enhance()``) is provided for optional AI personalisation.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from leads_angel.models import Lead, OutreachChannel, PipelineStage
from leads_angel.outreach import DraftMessage, draft_message

# Map pipeline stage to default template names
STAGE_TEMPLATE_MAP = {
    PipelineStage.QUALIFIED: "cold_email",
    PipelineStage.OUTREACH_SENT: "follow_up_1",
    PipelineStage.NURTURE: "follow_up_2",
    PipelineStage.ENGAGED: "materials_intro",
}


@dataclass
class DraftResult:
    draft: DraftMessage
    llm_enhanced: bool = False


class DrafterAgent:
    """Generate a personalised outreach draft for a lead.

    Usage::

        agent = DrafterAgent()
        result = agent.run(lead, stage=PipelineStage.QUALIFIED)
        print(result.draft.preview())
    """

    def run(
        self,
        lead: Lead,
        stage: Optional[PipelineStage] = None,
        template_name: Optional[str] = None,
        channel: OutreachChannel = OutreachChannel.EMAIL,
    ) -> DraftResult:
        """Draft an outreach message for *lead*.

        Parameters
        ----------
        lead:
            Target investor.
        stage:
            Current pipeline stage — used to select a default template if
            *template_name* is not provided.
        template_name:
            Override the auto-selected template.
        channel:
            Outreach channel for compliance checks.
        """
        if template_name is None:
            effective_stage = stage or lead.stage
            template_name = STAGE_TEMPLATE_MAP.get(effective_stage, "cold_email")

        draft = draft_message(lead, template_name, channel=channel)

        # Optional LLM enhancement
        enhanced_body = self._llm_enhance(draft.body, lead)
        llm_used = False
        if enhanced_body and enhanced_body != draft.body:
            draft.body = enhanced_body
            llm_used = True

        return DraftResult(draft=draft, llm_enhanced=llm_used)

    # ------------------------------------------------------------------
    # Overridable hook
    # ------------------------------------------------------------------

    def _llm_enhance(self, body: str, lead: Lead) -> str:
        """Optional LLM personalisation.  Override with real LLM call."""
        # Default: no-op.  Override to call OpenAI / Anthropic / Grok.
        return body
