from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import pandas as pd
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .db_models import AuditRecord, MarketObservationRecord, MarketSnapshotRecord


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str, separators=(",", ":"))


def _dt(value: Any, default: datetime | None = None) -> datetime:
    if value is None or (isinstance(value, float) and math.isnan(value)) or pd.isna(value):
        return default or datetime.now(timezone.utc)
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _clean(value: Any) -> Any:
    if value is None or (not isinstance(value, (list, dict)) and pd.isna(value)):
        return None
    if isinstance(value, Decimal):
        return str(value)
    if hasattr(value, "item"):
        value = value.item()
    return value


def create_snapshot_from_import(
    db: Session,
    *,
    import_id: str,
    original_name: str,
    frame: pd.DataFrame,
    findings: list[dict[str, Any]],
) -> MarketSnapshotRecord:
    rejected_rows = {int(item["row"]) - 2 for item in findings if item["severity"] in {"HIGH", "CRITICAL"}}
    rows: list[dict[str, Any]] = []
    source_kinds: set[str] = set()
    for index, series in frame.iterrows():
        if int(index) in rejected_rows:
            continue
        row = {str(key): _clean(value) for key, value in series.to_dict().items()}
        row.setdefault("settlement_type", "DELIVERABLE")
        row.setdefault("direction", "LONG_BASE")
        row.setdefault("base_discount_factor", "1")
        row.setdefault("quote_discount_factor", "1")
        row.setdefault("basis_bps", "0")
        row.setdefault("liquidity_bps", "0")
        row.setdefault("dispersion_bps", row.get("cross_source_dispersion_bps") or "0")
        row.setdefault("source_name", "User import")
        row["pair"] = str(row["pair"]).upper()
        row["source_kind"] = str(row["source_kind"]).upper()
        source_kinds.add(row["source_kind"])
        rows.append(row)
        row_findings = next((item for item in findings if int(item["row"]) - 2 == int(index)), None)
        db.add(
            MarketObservationRecord(
                import_id=import_id, pair=row["pair"], tenor=str(row["tenor"]).upper(), payload_json=_dump(row),
                quality_status=(row_findings or {}).get("severity", "PASS"), source_kind=row["source_kind"],
                source_name=str(row.get("source_name") or "User import"), source_url=row.get("source_url"),
                observed_at=_dt(row.get("observed_at")), effective_at=_dt(row.get("effective_at"), None) if row.get("effective_at") else None,
                ingested_at=_dt(row.get("ingested_at")), expires_at=_dt(row.get("expires_at"), None) if row.get("expires_at") else None,
            )
        )
    mode = "LIVE" if rows and source_kinds.issubset({"BROKER", "USER"}) else "SIMULATION"
    summary = {
        "accepted": len(rows), "rejected": len(frame) - len(rows),
        "critical": sum(item["severity"] == "CRITICAL" for item in findings),
        "high": sum(item["severity"] == "HIGH" for item in findings),
        "warnings": sum(item["severity"] in {"LOW", "MEDIUM"} for item in findings),
        "source_kinds": sorted(source_kinds),
    }
    record = MarketSnapshotRecord(
        name=f"{original_name} · {datetime.now(timezone.utc).isoformat(timespec='seconds')}", status="STAGED", mode=mode,
        source_import_id=import_id, data_json=_dump(rows), quality_summary_json=_dump(summary), created_by="LOCAL_USER",
    )
    db.add(record)
    db.flush()
    return record


def snapshot_dict(record: MarketSnapshotRecord, include_data: bool = False) -> dict[str, Any]:
    result = {
        "id": record.id, "name": record.name, "status": record.status, "mode": record.mode,
        "source_import_id": record.source_import_id, "quality_summary": json.loads(record.quality_summary_json),
        "created_by": record.created_by, "approved_by": record.approved_by, "is_active": record.is_active,
        "created_at": record.created_at.isoformat(),
        "approved_at": record.approved_at.isoformat() if record.approved_at else None,
        "activated_at": record.activated_at.isoformat() if record.activated_at else None,
    }
    if include_data:
        result["data"] = json.loads(record.data_json)
    return result


def approve_snapshot(db: Session, record: MarketSnapshotRecord, actor: str) -> None:
    summary = json.loads(record.quality_summary_json)
    if not json.loads(record.data_json):
        raise ValueError("Snapshot has no accepted observations")
    if summary.get("critical") or summary.get("high"):
        raise ValueError("Snapshot contains blocking data-quality findings")
    record.status = "APPROVED"
    record.approved_by = actor
    record.approved_at = datetime.now(timezone.utc)
    db.add(AuditRecord(event_type="MARKET_SNAPSHOT_APPROVED", entity_type="market_snapshot", entity_id=record.id, payload_json=_dump({"actor": actor})))


def activate_snapshot(db: Session, record: MarketSnapshotRecord, actor: str) -> None:
    if record.status not in {"APPROVED", "ACTIVE"}:
        raise ValueError("Snapshot must be approved before activation")
    db.execute(update(MarketSnapshotRecord).where(MarketSnapshotRecord.is_active.is_(True), MarketSnapshotRecord.id != record.id).values(is_active=False, status="SUPERSEDED"))
    record.status = "ACTIVE"
    record.is_active = True
    record.activated_at = datetime.now(timezone.utc)
    db.add(AuditRecord(event_type="MARKET_SNAPSHOT_ACTIVATED", entity_type="market_snapshot", entity_id=record.id, payload_json=_dump({"actor": actor, "mode": record.mode})))


def active_snapshot(db: Session) -> MarketSnapshotRecord | None:
    return db.scalar(select(MarketSnapshotRecord).where(MarketSnapshotRecord.is_active.is_(True)).order_by(MarketSnapshotRecord.activated_at.desc()))
