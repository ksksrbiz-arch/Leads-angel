"""
Outreach template engine.

Loads message templates from the ``templates/`` directory and renders them
with lead-specific context variables.  Every rendered message is returned as
a :class:`DraftMessage` that must be reviewed by a human before sending.

Template files use a simple ``{{variable}}`` syntax so they are readable as
plain text without any additional tooling.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional

from leads_angel.models import Lead, OutreachChannel

# ---------------------------------------------------------------------------
# Template directory — default is sibling ``templates/`` folder
# ---------------------------------------------------------------------------

_DEFAULT_TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"


@dataclass
class DraftMessage:
    """A rendered outreach message ready for human review."""

    lead_id: str
    template_name: str
    channel: OutreachChannel
    subject: str
    body: str
    requires_human_review: bool = True  # always True — compliance guardrail
    compliance_flag: str = ""           # non-empty if automated check raised concern

    def preview(self) -> str:
        return (
            f"To   : {self.lead_id}\n"
            f"Chan : {self.channel.value}\n"
            f"Subj : {self.subject}\n"
            f"{'─' * 60}\n"
            f"{self.body}\n"
            f"{'─' * 60}\n"
            f"⚠ Requires human review: {self.requires_human_review}\n"
            + (f"⛔ Compliance flag: {self.compliance_flag}\n" if self.compliance_flag else "")
        )


# ---------------------------------------------------------------------------
# Template loader
# ---------------------------------------------------------------------------


def _load_template(name: str, template_dir: Path) -> str:
    """Read a template file by name (with or without .txt extension)."""
    for candidate in (name, f"{name}.txt"):
        path = template_dir / candidate
        if path.exists():
            return path.read_text(encoding="utf-8")
    available = [p.name for p in template_dir.glob("*.txt")]
    raise FileNotFoundError(
        f"Template '{name}' not found in {template_dir}. "
        f"Available: {available}"
    )


def _render(template: str, context: Dict[str, str]) -> str:
    """Replace ``{{key}}`` placeholders with *context* values."""

    def replacer(match: re.Match) -> str:
        key = match.group(1).strip()
        return context.get(key, match.group(0))  # leave unreplaced if missing

    return re.sub(r"\{\{([^}]+)\}\}", replacer, template)


# ---------------------------------------------------------------------------
# Context builders
# ---------------------------------------------------------------------------


def build_lead_context(lead: Lead) -> Dict[str, str]:
    """Return a flat string dict of all substitution variables for *lead*."""
    check_range = ""
    if lead.typical_check_min and lead.typical_check_max:
        check_range = f"${lead.typical_check_min:,}–${lead.typical_check_max:,}"
    elif lead.typical_check_max:
        check_range = f"up to ${lead.typical_check_max:,}"

    return {
        "first_name": lead.first_name or "there",
        "last_name": lead.last_name or "",
        "full_name": lead.full_name or "there",
        "company": lead.company or "",
        "title": lead.title or "",
        "location": lead.location or "",
        "source": lead.source or "",
        "check_range": check_range,
        "bio_snippet": lead.bio_snippet or "",
        "notes": lead.notes or "",
        # Standard 1Commerce / raise context
        "raise_amount": "$75,000–$150,000",
        "equity_offered": "10% silent equity",
        "founder_name": "Anton",
        "company_name": "1Commerce LLC",
        "pitch_url": "https://1commerce.io/invest",
        "one_pager_url": "https://1commerce.io/one-pager.pdf",
        "calendar_url": "https://cal.com/1commerce",
        "email": "invest@1commerce.io",
    }


# ---------------------------------------------------------------------------
# Main API
# ---------------------------------------------------------------------------


def draft_message(
    lead: Lead,
    template_name: str,
    channel: OutreachChannel = OutreachChannel.EMAIL,
    extra_context: Optional[Dict[str, str]] = None,
    template_dir: Optional[Path] = None,
) -> DraftMessage:
    """Render a personalised outreach message for *lead*.

    Parameters
    ----------
    lead:
        The target investor lead.
    template_name:
        Name of the template file to use (without ``.txt``).
    channel:
        Outreach channel (affects compliance checks).
    extra_context:
        Additional variables to merge into the template context.
    template_dir:
        Override the default ``templates/`` directory.

    Returns
    -------
    DraftMessage
        Always has ``requires_human_review=True``.  Inspect
        ``compliance_flag`` for automated concerns.
    """
    tdir = Path(template_dir) if template_dir else _DEFAULT_TEMPLATE_DIR
    raw = _load_template(template_name, tdir)

    context = build_lead_context(lead)
    if extra_context:
        context.update(extra_context)

    rendered = _render(raw, context)

    # Split subject / body — templates may start with "Subject: …\n\n"
    subject = ""
    body = rendered
    if rendered.startswith("Subject:"):
        lines = rendered.split("\n", 2)
        subject = lines[0].replace("Subject:", "").strip()
        body = lines[2].strip() if len(lines) > 2 else ""

    compliance_flag = _compliance_check(body, channel)

    return DraftMessage(
        lead_id=lead.id,
        template_name=template_name,
        channel=channel,
        subject=subject,
        body=body,
        requires_human_review=True,
        compliance_flag=compliance_flag,
    )


def _compliance_check(body: str, channel: OutreachChannel) -> str:
    """Basic automated compliance scan.  Returns a warning string or ''."""
    lower = body.lower()
    flags = []

    # Phrases that could constitute a general solicitation under 506(b)
    solicitation_phrases = [
        "guaranteed return", "guaranteed profit",
        "risk-free", "no risk",
        "invest now", "limited time offer",
        "everyone is invited", "open to all investors",
    ]
    for phrase in solicitation_phrases:
        if phrase in lower:
            flags.append(f"Potential improper solicitation phrase: '{phrase}'")

    # LinkedIn-specific caution
    if channel == OutreachChannel.LINKEDIN and len(body) > 300:
        flags.append(
            "LinkedIn message is long (>300 chars); consider shortening to reduce ban risk."
        )

    return "; ".join(flags)
