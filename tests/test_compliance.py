"""Tests for leads_angel.compliance"""

import json
import tempfile
from pathlib import Path

import pytest

from leads_angel.compliance import (
    ComplianceLogger,
    check_lead_consent,
    pre_send_check,
    REQUIRED_DISCLOSURE,
)
from leads_angel.models import Lead


# ---------------------------------------------------------------------------
# pre_send_check
# ---------------------------------------------------------------------------


def test_pre_send_clean_message():
    body = "Hi Jane, I wanted to reach out about a passive equity opportunity."
    warnings = pre_send_check(body, channel="email")
    assert warnings == []


def test_pre_send_blocked_phrase():
    body = "This is a guaranteed return investment opportunity."
    warnings = pre_send_check(body, channel="email", regulation="506b")
    assert any("guaranteed return" in w for w in warnings)


def test_pre_send_linkedin_warning():
    body = "Hi there, " + "x" * 350
    warnings = pre_send_check(body, channel="linkedin")
    assert any("LinkedIn" in w for w in warnings)


def test_pre_send_short_message_warning():
    warnings = pre_send_check("Hi", channel="email")
    assert any("short" in w.lower() for w in warnings)


def test_pre_send_506c_allows_solicitation():
    body = "This opportunity is open to all investors."
    # Under 506c these are allowed (no blocked phrases for 506c)
    warnings = pre_send_check(body, channel="email", regulation="506c")
    # The specific 506b phrase "open to all investors" should not be flagged under 506c
    assert all("506(b)" not in w for w in warnings)


# ---------------------------------------------------------------------------
# check_lead_consent
# ---------------------------------------------------------------------------


def test_check_lead_consent_ok():
    lead = Lead(consented_to_contact=True, is_accredited=True)
    issues = check_lead_consent(lead)
    assert issues == []


def test_check_lead_no_consent():
    lead = Lead(consented_to_contact=False, is_accredited=True)
    issues = check_lead_consent(lead)
    assert any("consent" in i.lower() for i in issues)


def test_check_lead_unknown_accreditation():
    lead = Lead(consented_to_contact=True, is_accredited=None)
    issues = check_lead_consent(lead)
    assert any("accreditation" in i.lower() for i in issues)


# ---------------------------------------------------------------------------
# ComplianceLogger
# ---------------------------------------------------------------------------


def test_compliance_logger_appends_events():
    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = str(Path(tmpdir) / "test_audit.jsonl")
        logger = ComplianceLogger(log_path=log_path)

        logger.log("outreach_draft", lead_id="abc-123", channel="email", reviewed_by_human=True)
        logger.log("stage_advance", lead_id="abc-123", channel="", flag="")

        events = logger.read_events()
        assert len(events) == 2
        assert events[0].event_type == "outreach_draft"
        assert events[1].event_type == "stage_advance"


def test_compliance_logger_flagged_events():
    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = str(Path(tmpdir) / "test_audit.jsonl")
        logger = ComplianceLogger(log_path=log_path)

        logger.log("outreach_draft", flag="Blocked phrase detected")
        logger.log("outreach_draft", flag="")  # clean

        flagged = logger.flagged_events()
        assert len(flagged) == 1
        assert flagged[0].flag == "Blocked phrase detected"


def test_compliance_logger_empty_file():
    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = str(Path(tmpdir) / "nonexistent.jsonl")
        logger = ComplianceLogger(log_path=log_path)
        assert logger.read_events() == []


def test_compliance_logger_unreviewed_outreach():
    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = str(Path(tmpdir) / "test_audit.jsonl")
        logger = ComplianceLogger(log_path=log_path)

        logger.log("outreach_draft", reviewed_by_human=False)
        logger.log("outreach_draft", reviewed_by_human=True)
        logger.log("stage_advance", reviewed_by_human=False)  # not outreach type

        unreviewed = logger.unreviewed_outreach()
        assert len(unreviewed) == 1
        assert unreviewed[0].reviewed_by_human is False


def test_compliance_event_serialisation():
    with tempfile.TemporaryDirectory() as tmpdir:
        log_path = str(Path(tmpdir) / "test_audit.jsonl")
        logger = ComplianceLogger(log_path=log_path, operator_id="test-user")
        logger.log("test_event", lead_id="xyz", extra={"key": "value"})

        # Read raw file and verify JSON structure
        raw = Path(log_path).read_text()
        obj = json.loads(raw.strip())
        assert obj["operator_id"] == "test-user"
        assert obj["extra"] == {"key": "value"}
