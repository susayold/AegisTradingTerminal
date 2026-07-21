"""Initial local terminal schema.

Revision ID: 20260720_0001
Revises: None
Create Date: 2026-07-20
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260720_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "instruments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("pair", sa.String(length=16), nullable=False),
        sa.Column("convention_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_instruments_pair"), "instruments", ["pair"], unique=True)
    op.create_table(
        "decision_cases",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("instrument", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("thesis", sa.Text(), nullable=False),
        sa.Column("invalidation_condition", sa.Text(), nullable=False),
        sa.Column("horizon", sa.String(length=64), nullable=False),
        sa.Column("target_rate", sa.String(length=64), nullable=True),
        sa.Column("stop_rate", sa.String(length=64), nullable=True),
        sa.Column("snapshot_json", sa.Text(), nullable=False),
        sa.Column("result_json", sa.Text(), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("outcome_rate", sa.String(length=64), nullable=True),
        sa.Column("outcome_pnl", sa.String(length=64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_decision_cases_instrument"), "decision_cases", ["instrument"], unique=False)
    op.create_index(op.f("ix_decision_cases_status"), "decision_cases", ["status"], unique=False)
    op.create_table(
        "news_evidence",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source", sa.String(length=128), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snippet", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("discovery_source", sa.String(length=64), nullable=False),
        sa.Column("analysis_json", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("url"),
    )
    op.create_index(op.f("ix_news_evidence_content_hash"), "news_evidence", ["content_hash"], unique=False)
    op.create_index(op.f("ix_news_evidence_source"), "news_evidence", ["source"], unique=False)
    op.create_table(
        "market_imports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("original_name", sa.String(length=255), nullable=False),
        sa.Column("stored_name", sa.String(length=255), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("accepted_count", sa.Integer(), nullable=False),
        sa.Column("rejected_count", sa.Integer(), nullable=False),
        sa.Column("findings_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=64), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_audit_events_event_type"), "audit_events", ["event_type"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_audit_events_event_type"), table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_table("market_imports")
    op.drop_index(op.f("ix_news_evidence_source"), table_name="news_evidence")
    op.drop_index(op.f("ix_news_evidence_content_hash"), table_name="news_evidence")
    op.drop_table("news_evidence")
    op.drop_index(op.f("ix_decision_cases_status"), table_name="decision_cases")
    op.drop_index(op.f("ix_decision_cases_instrument"), table_name="decision_cases")
    op.drop_table("decision_cases")
    op.drop_index(op.f("ix_instruments_pair"), table_name="instruments")
    op.drop_table("instruments")
