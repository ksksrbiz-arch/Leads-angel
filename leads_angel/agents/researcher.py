"""
Researcher Agent — enriches a lead's public profile data.

In its basic form the researcher merges structured fields that the user
provides.  When an LLM API key is available it will generate a bio summary
from any raw text provided via ``raw_profile_text``.

Override ``_llm_summarise()`` to plug in your preferred LLM provider
(OpenAI, Anthropic, Grok, etc.).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from leads_angel.models import InvestorType, Lead
from leads_angel.scorer import PASSIVE_KEYWORDS, SECTOR_KEYWORDS, apply_score


@dataclass
class ResearchResult:
    lead: Lead
    bio_summary: str
    sector_keywords_found: list
    passive_keywords_found: list
    enrichment_confidence: float  # 0.0–1.0


class ResearcherAgent:
    """Enrich a lead with available public signals.

    Usage::

        agent = ResearcherAgent()
        result = agent.run(lead, raw_profile_text="Senior partner at XYZ ...")
    """

    def run(
        self,
        lead: Lead,
        raw_profile_text: str = "",
        overwrite_bio: bool = False,
    ) -> ResearchResult:
        """Enrich *lead* with data from *raw_profile_text* and re-score.

        Parameters
        ----------
        lead:
            The lead object to enrich (mutated in place).
        raw_profile_text:
            Free-form text from a LinkedIn profile, directory listing, etc.
        overwrite_bio:
            If True, replace any existing ``bio_snippet`` with the new text.
        """
        combined = " ".join(
            filter(None, [raw_profile_text, lead.bio_snippet, lead.notes])
        )

        if raw_profile_text and (overwrite_bio or not lead.bio_snippet):
            lead.bio_snippet = raw_profile_text[:1000]  # cap storage

        # Detect sector keywords
        sector_hits = [kw for kw in SECTOR_KEYWORDS if kw in combined.lower()]
        passive_hits = [kw for kw in PASSIVE_KEYWORDS if kw in combined.lower()]

        # Auto-infer flags if not already set
        if lead.sector_fit is None and sector_hits:
            lead.sector_fit = True
        if lead.is_passive_interest is None and passive_hits:
            lead.is_passive_interest = True

        # Try to infer investor type from title
        if lead.investor_type == InvestorType.UNKNOWN and lead.title:
            lead.investor_type = self._infer_investor_type(lead.title)

        # LLM-generated bio summary (stub — returns cleaned text by default)
        bio_summary = self._llm_summarise(combined)

        # Compute confidence based on how much data we have
        data_points = sum(
            bool(x)
            for x in [
                lead.email,
                lead.linkedin_url,
                lead.company,
                lead.title,
                lead.bio_snippet,
                lead.location,
            ]
        )
        confidence = min(1.0, data_points / 6.0)

        apply_score(lead)

        return ResearchResult(
            lead=lead,
            bio_summary=bio_summary,
            sector_keywords_found=sector_hits,
            passive_keywords_found=passive_hits,
            enrichment_confidence=confidence,
        )

    # ------------------------------------------------------------------
    # Overridable hooks
    # ------------------------------------------------------------------

    def _llm_summarise(self, text: str) -> str:
        """Generate a short bio summary.  Override to use a real LLM."""
        # Basic extractive fallback: return first two sentences
        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        return " ".join(sentences[:2])[:500]

    @staticmethod
    def _infer_investor_type(title: str) -> InvestorType:
        t = title.lower()
        if any(k in t for k in ("angel", "investor")):
            return InvestorType.ANGEL
        if any(k in t for k in ("partner", "venture", "vc", "principal")):
            return InvestorType.VC_PARTNER
        if any(k in t for k in ("family office", "wealth")):
            return InvestorType.FAMILY_OFFICE
        return InvestorType.UNKNOWN
