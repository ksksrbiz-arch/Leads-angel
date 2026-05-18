"""Tests for outreach template rendering"""

import tempfile
from pathlib import Path

import pytest

from leads_angel.models import Lead, OutreachChannel
from leads_angel.outreach import (
    DraftMessage,
    build_lead_context,
    draft_message,
    _compliance_check,
    _render,
)


# ---------------------------------------------------------------------------
# Context building
# ---------------------------------------------------------------------------


def test_build_lead_context_basic():
    lead = Lead(first_name="Alice", last_name="Doe", company="AgTech Inc")
    ctx = build_lead_context(lead)
    assert ctx["first_name"] == "Alice"
    assert ctx["full_name"] == "Alice Doe"
    assert ctx["company"] == "AgTech Inc"
    assert "raise_amount" in ctx
    assert "equity_offered" in ctx


def test_build_lead_context_check_range():
    lead = Lead(typical_check_min=25000, typical_check_max=100000)
    ctx = build_lead_context(lead)
    assert "$25,000–$100,000" in ctx["check_range"]


def test_build_lead_context_no_name_fallback():
    lead = Lead()  # no names
    ctx = build_lead_context(lead)
    assert ctx["first_name"] == "there"


# ---------------------------------------------------------------------------
# Template rendering
# ---------------------------------------------------------------------------


def test_render_replaces_placeholders():
    template = "Hello {{first_name}}, welcome to {{company_name}}."
    result = _render(template, {"first_name": "Bob", "company_name": "Acme"})
    assert result == "Hello Bob, welcome to Acme."


def test_render_leaves_unknown_placeholders():
    template = "Hello {{unknown_key}}."
    result = _render(template, {})
    assert "{{unknown_key}}" in result


# ---------------------------------------------------------------------------
# Draft message from templates
# ---------------------------------------------------------------------------


def _make_template_dir(templates: dict) -> Path:
    """Create a temporary directory with template files."""
    tmpdir = Path(tempfile.mkdtemp())
    for name, content in templates.items():
        (tmpdir / f"{name}.txt").write_text(content, encoding="utf-8")
    return tmpdir


def test_draft_message_renders_template():
    tdir = _make_template_dir(
        {"test_tpl": "Subject: Hello {{first_name}}\n\nDear {{first_name}}, thanks."}
    )
    lead = Lead(first_name="Jane", last_name="Smith")
    draft = draft_message(lead, "test_tpl", template_dir=tdir)
    assert "Jane" in draft.subject
    assert "Jane" in draft.body
    assert draft.requires_human_review is True


def test_draft_message_parses_subject():
    tdir = _make_template_dir(
        {"subj_tpl": "Subject: My Subject Line\n\nBody here."}
    )
    lead = Lead(first_name="X")
    draft = draft_message(lead, "subj_tpl", template_dir=tdir)
    assert draft.subject == "My Subject Line"
    assert draft.body == "Body here."


def test_draft_message_file_not_found():
    tdir = _make_template_dir({})
    lead = Lead()
    with pytest.raises(FileNotFoundError):
        draft_message(lead, "nonexistent", template_dir=tdir)


# ---------------------------------------------------------------------------
# Compliance check
# ---------------------------------------------------------------------------


def test_compliance_check_clean():
    flag = _compliance_check("Hi Jane, interested in a passive equity role?", "email")
    assert flag == ""


def test_compliance_check_blocked_phrase():
    flag = _compliance_check("This is a guaranteed return opportunity.", "email")
    assert "guaranteed return" in flag


def test_compliance_check_linkedin_long_message():
    flag = _compliance_check("x" * 400, "linkedin")
    assert "LinkedIn" in flag


def test_draft_message_sets_compliance_flag():
    tdir = _make_template_dir(
        {"bad_tpl": "Subject: Invest\n\nThis offers guaranteed return for everyone."}
    )
    lead = Lead(first_name="T")
    draft = draft_message(lead, "bad_tpl", template_dir=tdir)
    assert draft.compliance_flag != ""


# ---------------------------------------------------------------------------
# DraftMessage preview
# ---------------------------------------------------------------------------


def test_draft_message_preview():
    draft = DraftMessage(
        lead_id="abc-123",
        template_name="cold_email",
        channel=OutreachChannel.EMAIL,
        subject="Hello",
        body="Test body.",
    )
    preview = draft.preview()
    assert "abc-123" in preview
    assert "Hello" in preview
    assert "Test body" in preview
    assert "human review" in preview.lower()
