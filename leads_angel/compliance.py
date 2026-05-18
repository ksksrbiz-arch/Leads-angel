"""
Compliance module — audit logging, template flagging, and guardrails.

Every automated action that touches investors must pass through this layer.
The :class:`ComplianceLogger` writes structured entries to the database and
can surface warnings to the human operator before any message is sent.

Reg D 506(b) / 506(c) guidance is *not* legal advice — always have an
attorney review templates and confirm the solicitation framework you operate
under before running outreach at scale.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from leads_angel.models import Lead, PipelineStage

# ---------------------------------------------------------------------------
# Compliance event dataclass
# ---------------------------------------------------------------------------


@dataclass
class ComplianceEvent:
    """A single compliance audit log entry."""

    timestamp: str
    event_type: str         # e.g. "outreach_draft", "stage_advance", "template_flag"
    lead_id: Optional[str]
    template_name: str
    channel: str
    reviewed_by_human: bool
    flag: str               # empty string = clean, else warning text
    operator_id: str        # who triggered the action (future: user auth)
    extra: dict             # any additional context

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Compliance logger
# ---------------------------------------------------------------------------


class ComplianceLogger:
    """Append-only JSON-Lines compliance audit log.

    Each event is written as a single JSON line to *log_path*.  The log
    is append-only — entries are never modified or deleted.  In production,
    this file should be backed up and retained per your securities attorney's
    advice.
    """

    def __init__(
        self,
        log_path: str = "compliance_audit.jsonl",
        operator_id: str = "system",
    ) -> None:
        self.log_path = Path(log_path)
        self.operator_id = operator_id

    def log(
        self,
        event_type: str,
        lead_id: Optional[str] = None,
        template_name: str = "",
        channel: str = "",
        reviewed_by_human: bool = False,
        flag: str = "",
        extra: Optional[dict] = None,
    ) -> ComplianceEvent:
        event = ComplianceEvent(
            timestamp=datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
            event_type=event_type,
            lead_id=lead_id,
            template_name=template_name,
            channel=channel,
            reviewed_by_human=reviewed_by_human,
            flag=flag,
            operator_id=self.operator_id,
            extra=extra or {},
        )
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event.to_dict()) + "\n")
        return event

    def read_events(self) -> List[ComplianceEvent]:
        """Read all events from the log file."""
        if not self.log_path.exists():
            return []
        events = []
        with self.log_path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                data = json.loads(line)
                events.append(ComplianceEvent(**data))
        return events

    def flagged_events(self) -> List[ComplianceEvent]:
        """Return only events that have a non-empty compliance flag."""
        return [e for e in self.read_events() if e.flag]

    def unreviewed_outreach(self) -> List[ComplianceEvent]:
        """Return outreach events that have not been marked reviewed by human."""
        return [
            e for e in self.read_events()
            if e.event_type == "outreach_draft" and not e.reviewed_by_human
        ]


# ---------------------------------------------------------------------------
# Pre-send compliance gate
# ---------------------------------------------------------------------------

# Phrases that must NOT appear in any outreach under Reg D 506(b)
BLOCKED_PHRASES_506B = [
    "guaranteed return",
    "guaranteed profit",
    "risk-free",
    "no risk",
    "invest now",
    "limited time offer",
    "open to all investors",
    "everyone is invited",
    "accredited or not",
    "anyone can invest",
]

# Additional disclosures required in outreach (reminder text)
REQUIRED_DISCLOSURE = (
    "This communication is intended solely for accredited investors as "
    "defined under Rule 501 of Regulation D.  This is not an offer to sell "
    "or a solicitation of an offer to buy any security.  Any offering will "
    "be conducted only pursuant to a private placement memorandum or "
    "subscription agreement."
)


def pre_send_check(
    body: str,
    channel: str,
    regulation: str = "506b",
) -> List[str]:
    """Run pre-send compliance checks and return a list of warnings.

    An empty list means the message passed automated checks — it still
    requires human review before sending.

    Parameters
    ----------
    body:
        The rendered message body.
    channel:
        Outreach channel name (e.g. "email", "linkedin").
    regulation:
        ``"506b"`` (no general solicitation) or ``"506c"``
        (general solicitation permitted, strict accreditation verification
        required).
    """
    warnings: List[str] = []
    lower = body.lower()

    if regulation == "506b":
        for phrase in BLOCKED_PHRASES_506B:
            if phrase in lower:
                warnings.append(
                    f"[506(b)] Blocked phrase detected: '{phrase}'. "
                    f"Remove before sending."
                )

    if channel.lower() == "linkedin":
        warnings.append(
            "[LinkedIn] Use manual or approved API routes only.  "
            "Bulk automation risks account restriction."
        )

    if len(body) < 50:
        warnings.append("Message body is very short — confirm this is intentional.")

    return warnings


def check_lead_consent(lead: Lead) -> List[str]:
    """Verify consent and accreditation fields are set for a lead."""
    issues = []
    if not lead.consented_to_contact:
        issues.append(
            "Lead has not consented to contact.  Obtain consent or verify "
            "warm-intro path before outreach."
        )
    if lead.is_accredited is None:
        issues.append(
            "Accreditation status unknown.  Gather accreditation signal "
            "before sending materials."
        )
    return issues
