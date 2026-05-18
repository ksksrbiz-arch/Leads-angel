"""
Command-line interface for the Leads Angel pipeline.

Usage examples::

    python -m leads_angel.cli add-lead --first-name Jane --last-name Doe \
        --email jane@example.com --source OEN --investor-type angel

    python -m leads_angel.cli list-leads

    python -m leads_angel.cli score --lead-id <uuid>

    python -m leads_angel.cli draft --lead-id <uuid> --template cold_email

    python -m leads_angel.cli stats
"""

from __future__ import annotations

import os
import sys

import click
from tabulate import tabulate

from leads_angel.compliance import ComplianceLogger, check_lead_consent, pre_send_check
from leads_angel.database import Database
from leads_angel.models import InvestorType, Lead, OutreachChannel, PipelineStage
from leads_angel.outreach import draft_message
from leads_angel.pipeline import Pipeline
from leads_angel.scorer import apply_score

DB_URL = os.environ.get("LEADS_DB_URL", "sqlite:///pipeline.db")


def _get_pipeline() -> Pipeline:
    return Pipeline(db_url=DB_URL)


def _get_compliance() -> ComplianceLogger:
    return ComplianceLogger(
        log_path=os.environ.get("COMPLIANCE_LOG", "compliance_audit.jsonl")
    )


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------


@click.group()
def cli() -> None:
    """Leads Angel — Automated Silent Investor Pipeline for 1Commerce LLC."""


# ---------------------------------------------------------------------------
# add-lead
# ---------------------------------------------------------------------------


@cli.command("add-lead")
@click.option("--first-name", default="", help="Investor first name")
@click.option("--last-name", default="", help="Investor last name")
@click.option("--email", default=None, help="Email address")
@click.option("--linkedin", default=None, help="LinkedIn profile URL")
@click.option("--company", default=None, help="Company name")
@click.option("--title", default=None, help="Job title")
@click.option("--location", default=None, help="Location")
@click.option("--source", default="manual", help="Lead source (e.g. OEN, AngelList)")
@click.option(
    "--investor-type",
    default="unknown",
    type=click.Choice([t.value for t in InvestorType]),
    help="Investor type",
)
@click.option("--bio", default="", help="Bio snippet")
@click.option("--notes", default="", help="Additional notes")
@click.option("--check-min", default=None, type=int, help="Typical check min (USD)")
@click.option("--check-max", default=None, type=int, help="Typical check max (USD)")
@click.option("--accredited/--not-accredited", default=None, help="Accredited flag")
@click.option("--passive/--not-passive", default=None, help="Passive interest flag")
@click.option("--consented/--not-consented", default=False, help="Consent to contact")
def add_lead(
    first_name, last_name, email, linkedin, company, title, location,
    source, investor_type, bio, notes, check_min, check_max,
    accredited, passive, consented,
):
    """Add a new lead to the pipeline."""
    lead = Lead(
        first_name=first_name,
        last_name=last_name,
        email=email,
        linkedin_url=linkedin,
        company=company,
        title=title,
        location=location,
        source=source,
        investor_type=InvestorType(investor_type),
        bio_snippet=bio,
        notes=notes,
        typical_check_min=check_min,
        typical_check_max=check_max,
        is_accredited=accredited,
        is_passive_interest=passive,
        consented_to_contact=consented,
    )
    pipeline = _get_pipeline()
    pipeline.add_lead(lead)
    click.echo(f"✅ Lead added: {lead.full_name} (ID: {lead.id})")
    click.echo(f"   Stage: {lead.stage.value} | Score: {lead.fit_score}")


# ---------------------------------------------------------------------------
# list-leads
# ---------------------------------------------------------------------------


@cli.command("list-leads")
@click.option("--stage", default=None, help="Filter by stage")
@click.option("--min-score", default=None, type=float, help="Minimum fit score")
def list_leads(stage, min_score):
    """List leads in the pipeline."""
    pipeline = _get_pipeline()
    stage_enum = PipelineStage(stage) if stage else None
    leads = pipeline.list_leads(stage=stage_enum, min_score=min_score)
    if not leads:
        click.echo("No leads found.")
        return
    rows = [
        [
            l.id[:8] + "…",
            l.full_name,
            l.company or "",
            l.stage.value,
            l.fit_score or "—",
            l.source,
            l.email or "",
        ]
        for l in leads
    ]
    click.echo(
        tabulate(rows, headers=["ID", "Name", "Company", "Stage", "Score", "Source", "Email"])
    )


# ---------------------------------------------------------------------------
# score
# ---------------------------------------------------------------------------


@cli.command("score")
@click.option("--lead-id", required=True, help="Lead UUID")
def score_cmd(lead_id):
    """Re-score a lead and print the result."""
    pipeline = _get_pipeline()
    lead = pipeline.rescore_lead(lead_id)
    if lead is None:
        click.echo(f"Lead {lead_id} not found.", err=True)
        sys.exit(1)
    click.echo(f"Lead: {lead.full_name}")
    click.echo(f"Score: {lead.fit_score}/10")
    click.echo(f"Reasoning:\n  {lead.score_reasoning.replace(' | ', '\n  ')}")


# ---------------------------------------------------------------------------
# qualify
# ---------------------------------------------------------------------------


@cli.command("qualify")
@click.option("--lead-id", required=True, help="Lead UUID")
def qualify_cmd(lead_id):
    """Run the qualifier agent on a lead."""
    from leads_angel.agents.qualifier import QualifierAgent

    pipeline = _get_pipeline()
    lead = pipeline.get_lead(lead_id)
    if lead is None:
        click.echo(f"Lead {lead_id} not found.", err=True)
        sys.exit(1)
    result = QualifierAgent().run(lead)
    click.echo(f"Lead: {lead.full_name}")
    click.echo(f"Score: {result.score}/10  |  Recommendation: {result.recommendation.value.upper()}")
    click.echo(f"Suggested stage: {result.suggested_stage.value}")
    if result.hard_disqualifiers:
        click.echo(f"⛔ Hard disqualifiers:\n  " + "\n  ".join(result.hard_disqualifiers))
    click.echo("Reasoning:")
    for r in result.reasons:
        click.echo(f"  {r}")


# ---------------------------------------------------------------------------
# draft
# ---------------------------------------------------------------------------


@cli.command("draft")
@click.option("--lead-id", required=True, help="Lead UUID")
@click.option("--template", default="cold_email", help="Template name")
@click.option(
    "--channel",
    default="email",
    type=click.Choice([c.value for c in OutreachChannel]),
)
def draft_cmd(lead_id, template, channel):
    """Preview a drafted outreach message for a lead (NOT sent)."""
    pipeline = _get_pipeline()
    lead = pipeline.get_lead(lead_id)
    if lead is None:
        click.echo(f"Lead {lead_id} not found.", err=True)
        sys.exit(1)
    draft = draft_message(lead, template, channel=OutreachChannel(channel))

    # Pre-send compliance check
    warnings = pre_send_check(draft.body, channel)
    consent_issues = check_lead_consent(lead)

    click.echo(draft.preview())
    if warnings or consent_issues:
        click.echo("⚠️  Compliance warnings:")
        for w in warnings + consent_issues:
            click.echo(f"   • {w}")
    else:
        click.echo("✅ No automated compliance flags.")


# ---------------------------------------------------------------------------
# advance
# ---------------------------------------------------------------------------


@cli.command("advance")
@click.option("--lead-id", required=True, help="Lead UUID")
@click.option(
    "--stage",
    required=True,
    type=click.Choice([s.value for s in PipelineStage]),
    help="New pipeline stage",
)
@click.option("--notes", default="", help="Transition notes")
def advance_cmd(lead_id, stage, notes):
    """Advance a lead to a new pipeline stage."""
    pipeline = _get_pipeline()
    lead = pipeline.advance_stage(lead_id, PipelineStage(stage), notes=notes)
    if lead is None:
        click.echo(f"Lead {lead_id} not found.", err=True)
        sys.exit(1)
    click.echo(f"✅ {lead.full_name} advanced to: {lead.stage.value}")


# ---------------------------------------------------------------------------
# follow-ups
# ---------------------------------------------------------------------------


@cli.command("follow-ups")
@click.option("--days", default=7, type=int, help="Days since last contact threshold")
def follow_ups_cmd(days):
    """List leads overdue for follow-up."""
    from leads_angel.agents.scheduler import SchedulerAgent

    pipeline = _get_pipeline()
    tasks = SchedulerAgent(pipeline).run(days_threshold=days)
    if not tasks:
        click.echo("No leads currently due for follow-up.")
        return
    rows = [
        [
            t.lead.id[:8] + "…",
            t.lead.full_name,
            t.lead.stage.value,
            t.priority,
            t.days_since_contact if t.days_since_contact is not None else "—",
            t.suggested_template,
        ]
        for t in tasks
    ]
    click.echo(
        tabulate(
            rows,
            headers=["ID", "Name", "Stage", "Priority", "Days Since Contact", "Template"],
        )
    )


# ---------------------------------------------------------------------------
# stats
# ---------------------------------------------------------------------------


@cli.command("stats")
def stats_cmd():
    """Print pipeline summary statistics."""
    pipeline = _get_pipeline()
    stats = pipeline.summary_stats()
    click.echo(f"\n📊 Pipeline Summary")
    click.echo(f"  Total leads   : {stats['total_leads']}")
    click.echo(f"  Avg fit score : {stats['avg_fit_score'] or 'N/A'}")
    click.echo(f"  Emails sent   : {stats['total_sent']}")
    click.echo(f"  Replies       : {stats['total_replies']}")
    click.echo(f"  Reply rate    : {stats['reply_rate_pct']}%")
    click.echo("\n  Stage breakdown:")
    for stage, count in stats.get("stage_breakdown", {}).items():
        click.echo(f"    {stage:<20} {count}")


# ---------------------------------------------------------------------------
# compliance
# ---------------------------------------------------------------------------


@cli.command("compliance-report")
@click.option("--flagged-only/--all", default=True, help="Show only flagged events")
def compliance_report_cmd(flagged_only):
    """Print the compliance audit log."""
    logger = _get_compliance()
    events = logger.flagged_events() if flagged_only else logger.read_events()
    if not events:
        click.echo("No compliance events found.")
        return
    rows = [
        [
            e.timestamp[:19],
            e.event_type,
            e.lead_id[:8] + "…" if e.lead_id else "—",
            e.channel,
            "✅" if e.reviewed_by_human else "⏳",
            e.flag[:60] if e.flag else "",
        ]
        for e in events
    ]
    click.echo(
        tabulate(
            rows,
            headers=["Timestamp", "Event", "Lead", "Channel", "Reviewed", "Flag"],
        )
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


if __name__ == "__main__":
    cli()
