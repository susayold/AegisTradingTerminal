"""Decision OS: governed snapshots, model/event registry and richer journal.

Revision ID: 20260722_0002
Revises: 20260720_0001
Create Date: 2026-07-22
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260722_0002"
down_revision = "20260720_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("decision_cases") as batch:
        batch.add_column(sa.Column("decision_type", sa.String(32), nullable=False, server_default="NEW_EXPOSURE"))
        batch.add_column(sa.Column("confidence", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("alternative_hypothesis", sa.Text(), nullable=False, server_default=""))
        batch.add_column(sa.Column("expected_path", sa.Text(), nullable=False, server_default=""))
        batch.add_column(sa.Column("owner", sa.String(128), nullable=False, server_default="LOCAL_USER"))
        batch.add_column(sa.Column("review_date", sa.String(10), nullable=True))
        batch.add_column(sa.Column("snapshot_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("policy_version", sa.String(64), nullable=False, server_default="aegis-policy-1.0"))
        batch.add_column(sa.Column("approval_status", sa.String(24), nullable=False, server_default="NOT_REQUIRED"))
        batch.add_column(sa.Column("risk_acknowledged", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.create_index("ix_decision_cases_snapshot_id", ["snapshot_id"], unique=False)

    op.create_table(
        "market_observations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("import_id", sa.String(36), sa.ForeignKey("market_imports.id"), nullable=True),
        sa.Column("pair", sa.String(16), nullable=False), sa.Column("tenor", sa.String(16), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False), sa.Column("quality_status", sa.String(16), nullable=False),
        sa.Column("source_kind", sa.String(24), nullable=False), sa.Column("source_name", sa.String(255), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True), sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=True), sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for name, columns in (("import_id", ["import_id"]), ("pair", ["pair"]), ("tenor", ["tenor"]), ("quality_status", ["quality_status"]), ("source_kind", ["source_kind"]), ("observed_at", ["observed_at"])):
        op.create_index(f"ix_market_observations_{name}", "market_observations", columns, unique=False)

    op.create_table(
        "market_snapshots",
        sa.Column("id", sa.String(36), primary_key=True), sa.Column("name", sa.String(255), nullable=False),
        sa.Column("status", sa.String(24), nullable=False), sa.Column("mode", sa.String(24), nullable=False),
        sa.Column("source_import_id", sa.String(36), sa.ForeignKey("market_imports.id"), nullable=True),
        sa.Column("data_json", sa.Text(), nullable=False), sa.Column("quality_summary_json", sa.Text(), nullable=False),
        sa.Column("created_by", sa.String(128), nullable=False), sa.Column("approved_by", sa.String(128), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True), sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
    )
    for name in ("status", "mode", "is_active"):
        op.create_index(f"ix_market_snapshots_{name}", "market_snapshots", [name], unique=False)

    op.create_table(
        "risk_overrides",
        sa.Column("id", sa.String(36), primary_key=True), sa.Column("decision_id", sa.String(36), nullable=True),
        sa.Column("instrument", sa.String(16), nullable=False), sa.Column("limit_name", sa.String(128), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False), sa.Column("owner", sa.String(128), nullable=False),
        sa.Column("approver", sa.String(128), nullable=True), sa.Column("status", sa.String(24), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False), sa.Column("policy_version", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for name in ("decision_id", "instrument", "status"):
        op.create_index(f"ix_risk_overrides_{name}", "risk_overrides", [name], unique=False)

    op.create_table(
        "model_registry",
        sa.Column("id", sa.String(64), primary_key=True), sa.Column("name", sa.String(128), nullable=False),
        sa.Column("version", sa.String(64), nullable=False), sa.Column("status", sa.String(24), nullable=False),
        sa.Column("owner", sa.String(128), nullable=False), sa.Column("approved_use", sa.Text(), nullable=False),
        sa.Column("limitations", sa.Text(), nullable=False), sa.Column("metrics_json", sa.Text(), nullable=False),
        sa.Column("last_validated_at", sa.DateTime(timezone=True), nullable=True), sa.Column("next_validation_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_model_registry_version", "model_registry", ["version"], unique=False)
    op.create_index("ix_model_registry_status", "model_registry", ["status"], unique=False)

    op.create_table(
        "official_events",
        sa.Column("id", sa.String(36), primary_key=True), sa.Column("source", sa.String(128), nullable=False),
        sa.Column("title", sa.Text(), nullable=False), sa.Column("url", sa.Text(), nullable=True),
        sa.Column("currencies_json", sa.Text(), nullable=False), sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False), sa.Column("materiality", sa.String(16), nullable=False),
        sa.Column("status", sa.String(24), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for name in ("source", "event_type", "starts_at", "materiality"):
        op.create_index(f"ix_official_events_{name}", "official_events", [name], unique=False)


def downgrade() -> None:
    for table in ("official_events", "model_registry", "risk_overrides", "market_snapshots", "market_observations"):
        op.drop_table(table)
    with op.batch_alter_table("decision_cases") as batch:
        batch.drop_index("ix_decision_cases_snapshot_id")
        for column in ("risk_acknowledged", "approval_status", "policy_version", "snapshot_id", "review_date", "owner", "expected_path", "alternative_hypothesis", "confidence", "decision_type"):
            batch.drop_column(column)
