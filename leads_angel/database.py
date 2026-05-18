"""
SQLite-backed persistence layer using SQLAlchemy Core (no ORM).

Keeps the storage engine swappable: pass a different ``url`` (e.g.
``postgresql+psycopg2://…``) to move to Postgres/Supabase without any
other code changes.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    select,
    update,
    delete,
)
from sqlalchemy.engine import Engine

from leads_angel.models import (
    Interaction,
    InvestorType,
    Lead,
    OutreachChannel,
    PipelineStage,
)

metadata = MetaData()

# ---------------------------------------------------------------------------
# Table definitions
# ---------------------------------------------------------------------------

leads_table = Table(
    "leads",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("first_name", String(100), default=""),
    Column("last_name", String(100), default=""),
    Column("email", String(255), nullable=True),
    Column("linkedin_url", String(500), nullable=True),
    Column("company", String(255), nullable=True),
    Column("title", String(255), nullable=True),
    Column("location", String(255), nullable=True),
    Column("investor_type", String(50), default=InvestorType.UNKNOWN.value),
    Column("stage", String(50), default=PipelineStage.SEED.value),
    Column("source", String(255), default=""),
    Column("is_accredited", Boolean, nullable=True),
    Column("is_passive_interest", Boolean, nullable=True),
    Column("sector_fit", Boolean, nullable=True),
    Column("typical_check_min", Integer, nullable=True),
    Column("typical_check_max", Integer, nullable=True),
    Column("notes", Text, default=""),
    Column("bio_snippet", Text, default=""),
    Column("fit_score", Float, nullable=True),
    Column("score_reasoning", Text, default=""),
    Column("accreditation_verified", Boolean, default=False),
    Column("accreditation_method", String(255), default=""),
    Column("consented_to_contact", Boolean, default=False),
    Column("created_at", DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)),
    Column("updated_at", DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)),
    Column("last_contacted_at", DateTime, nullable=True),
)

interactions_table = Table(
    "interactions",
    metadata,
    Column("id", String(36), primary_key=True),
    Column("lead_id", String(36), nullable=False),
    Column("channel", String(50), default=OutreachChannel.EMAIL.value),
    Column("direction", String(20), default="outbound"),
    Column("subject", String(500), default=""),
    Column("body", Text, default=""),
    Column("template_name", String(100), default=""),
    Column("stage_before", String(50), nullable=True),
    Column("stage_after", String(50), nullable=True),
    Column("sent_at", DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None)),
    Column("reviewed_by_human", Boolean, default=False),
    Column("compliance_notes", Text, default=""),
)


# ---------------------------------------------------------------------------
# Database wrapper
# ---------------------------------------------------------------------------


class Database:
    """Thin wrapper around a SQLAlchemy engine.

    Usage::

        db = Database()          # in-memory SQLite (great for tests)
        db = Database("sqlite:///pipeline.db")
        db = Database("postgresql+psycopg2://user:pass@host/dbname")
    """

    def __init__(self, url: str = "sqlite:///:memory:") -> None:
        self._engine: Engine = create_engine(url, future=True)
        metadata.create_all(self._engine)

    # ------------------------------------------------------------------
    # Leads CRUD
    # ------------------------------------------------------------------

    def upsert_lead(self, lead: Lead) -> None:
        """Insert or replace a lead record."""
        lead.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        row = lead.to_dict()
        # Normalise datetime fields back to datetime objects for SQLAlchemy
        for key in ("created_at", "updated_at", "last_contacted_at"):
            if isinstance(row.get(key), str):
                row[key] = datetime.fromisoformat(row[key]) if row[key] else None

        with self._engine.begin() as conn:
            existing = conn.execute(
                select(leads_table).where(leads_table.c.id == lead.id)
            ).first()
            if existing:
                conn.execute(
                    update(leads_table)
                    .where(leads_table.c.id == lead.id)
                    .values(**row)
                )
            else:
                conn.execute(leads_table.insert().values(**row))

    def get_lead(self, lead_id: str) -> Optional[Lead]:
        """Return a single lead or *None* if not found."""
        with self._engine.connect() as conn:
            row = conn.execute(
                select(leads_table).where(leads_table.c.id == lead_id)
            ).mappings().first()
        if row is None:
            return None
        return self._row_to_lead(dict(row))

    def list_leads(
        self,
        stage: Optional[PipelineStage] = None,
        min_score: Optional[float] = None,
    ) -> List[Lead]:
        """Return all leads, optionally filtered by stage and minimum score."""
        stmt = select(leads_table)
        if stage is not None:
            stmt = stmt.where(leads_table.c.stage == stage.value)
        if min_score is not None:
            stmt = stmt.where(leads_table.c.fit_score >= min_score)
        with self._engine.connect() as conn:
            rows = conn.execute(stmt).mappings().all()
        return [self._row_to_lead(dict(r)) for r in rows]

    def delete_lead(self, lead_id: str) -> None:
        """Remove a lead and all its interactions."""
        with self._engine.begin() as conn:
            conn.execute(
                delete(interactions_table).where(
                    interactions_table.c.lead_id == lead_id
                )
            )
            conn.execute(
                delete(leads_table).where(leads_table.c.id == lead_id)
            )

    # ------------------------------------------------------------------
    # Interactions CRUD
    # ------------------------------------------------------------------

    def add_interaction(self, interaction: Interaction) -> None:
        """Append an interaction record."""
        row = interaction.to_dict()
        for key in ("sent_at",):
            if isinstance(row.get(key), str):
                row[key] = datetime.fromisoformat(row[key])
        with self._engine.begin() as conn:
            conn.execute(interactions_table.insert().values(**row))

    def list_interactions(self, lead_id: str) -> List[Interaction]:
        """Return all interactions for a given lead, oldest first."""
        with self._engine.connect() as conn:
            rows = conn.execute(
                select(interactions_table)
                .where(interactions_table.c.lead_id == lead_id)
                .order_by(interactions_table.c.sent_at)
            ).mappings().all()
        return [self._row_to_interaction(dict(r)) for r in rows]

    # ------------------------------------------------------------------
    # Analytics helpers
    # ------------------------------------------------------------------

    def stage_counts(self) -> dict:
        """Return a dict mapping stage name → count of leads in that stage."""
        from sqlalchemy import func

        with self._engine.connect() as conn:
            rows = conn.execute(
                select(
                    leads_table.c.stage,
                    func.count(leads_table.c.id).label("cnt"),
                ).group_by(leads_table.c.stage)
            ).all()
        return {row.stage: row.cnt for row in rows}

    def outreach_stats(self) -> dict:
        """Return high-level outreach statistics."""
        from sqlalchemy import func

        with self._engine.connect() as conn:
            total_sent = conn.execute(
                select(func.count(interactions_table.c.id)).where(
                    interactions_table.c.direction == "outbound"
                )
            ).scalar() or 0
            total_replies = conn.execute(
                select(func.count(interactions_table.c.id)).where(
                    interactions_table.c.direction == "inbound"
                )
            ).scalar() or 0
        reply_rate = (
            round(total_replies / total_sent * 100, 1) if total_sent else 0.0
        )
        return {
            "total_sent": total_sent,
            "total_replies": total_replies,
            "reply_rate_pct": reply_rate,
        }

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_lead(row: dict) -> Lead:
        row["investor_type"] = InvestorType(
            row.get("investor_type") or InvestorType.UNKNOWN.value
        )
        row["stage"] = PipelineStage(
            row.get("stage") or PipelineStage.SEED.value
        )
        for key in ("created_at", "updated_at", "last_contacted_at"):
            val = row.get(key)
            if isinstance(val, str):
                row[key] = datetime.fromisoformat(val) if val else None
        return Lead(**row)

    @staticmethod
    def _row_to_interaction(row: dict) -> Interaction:
        row["channel"] = OutreachChannel(
            row.get("channel") or OutreachChannel.EMAIL.value
        )
        for stage_key in ("stage_before", "stage_after"):
            val = row.get(stage_key)
            row[stage_key] = PipelineStage(val) if val else None
        for key in ("sent_at",):
            val = row.get(key)
            if isinstance(val, str):
                row[key] = datetime.fromisoformat(val)
        return Interaction(**row)
