from __future__ import annotations

import csv
import hashlib
import html
import io
import json
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any

import pandas as pd
from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from aegis_domain.data_quality import evaluate_market_data, quality_status
from aegis_domain.decision import evaluate_decision
from aegis_domain.models import CurrencyPairConvention, Direction, SettlementType, SourceKind, jsonable
from aegis_domain.portfolio import PositionExposure, aggregate_portfolio
from aegis_domain.pricing import price_fx_forward
from aegis_domain.risk import ScenarioShock, historical_risk, reverse_stress, run_scenarios

from .adapters.ai import analyze_news, lm_studio_health
from .adapters.macro import ecb_data, fred_series, new_york_fed_latest_rates, source_catalog
from .adapters.news import OFFICIAL_FEEDS, fetch_gdelt, fetch_official_feeds
from .config import get_settings
from .dashboard import build_dashboard
from .database import Base, SessionLocal, engine, get_db
from .db_models import (
    AuditRecord,
    DecisionRecord,
    InstrumentRecord,
    MarketImportRecord,
    MarketSnapshotRecord,
    ModelRegistryRecord,
    NewsRecord,
    OfficialEventRecord,
    RiskOverrideRecord,
)
from .decision_intelligence import calculate_position_sizing
from .domain_mapping import build_domain
from .import_quality import REQUIRED_IMPORT_COLUMNS, validate_import_frame
from .market_snapshots import active_snapshot, activate_snapshot, approve_snapshot, create_snapshot_from_import, snapshot_dict
from .reports import build_decision_pdf
from .schemas import (
    ConventionInput,
    DecisionCreate,
    DecisionOutcome,
    HistoricalRiskRequest,
    ModelRegistryInput,
    OfficialEventInput,
    PortfolioRiskRequest,
    PositionSizingRequest,
    ReverseStressRequest,
    RiskOverrideCreate,
    RiskOverrideReview,
    ScenarioRequest,
    SnapshotAction,
    ValuationRequest,
)


settings = get_settings()


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str, separators=(",", ":"))


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _record_to_dict(record: DecisionRecord) -> dict[str, Any]:
    return {
        "id": record.id,
        "instrument": record.instrument,
        "status": record.status,
        "thesis": record.thesis,
        "invalidation_condition": record.invalidation_condition,
        "horizon": record.horizon,
        "target_rate": record.target_rate,
        "stop_rate": record.stop_rate,
        "snapshot": json.loads(record.snapshot_json),
        "result": json.loads(record.result_json),
        "model_version": record.model_version,
        "outcome_rate": record.outcome_rate,
        "outcome_pnl": record.outcome_pnl,
        "notes": record.notes,
        "decision_type": record.decision_type,
        "confidence": record.confidence,
        "alternative_hypothesis": record.alternative_hypothesis,
        "expected_path": record.expected_path,
        "owner": record.owner,
        "review_date": record.review_date,
        "snapshot_id": record.snapshot_id,
        "policy_version": record.policy_version,
        "approval_status": record.approval_status,
        "risk_acknowledged": record.risk_acknowledged,
        "created_at": record.created_at.isoformat(),
        "updated_at": record.updated_at.isoformat(),
    }


def _news_to_dict(record: NewsRecord) -> dict[str, Any]:
    return {
        "id": record.id,
        "source": record.source,
        "title": record.title,
        "url": record.url,
        "published_at": record.published_at.isoformat() if record.published_at else None,
        "retrieved_at": record.retrieved_at.isoformat(),
        "snippet": record.snippet,
        "content_hash": record.content_hash,
        "discovery_source": record.discovery_source,
        "analysis": json.loads(record.analysis_json) if record.analysis_json else None,
    }


def _seed_instruments(db: Session) -> None:
    if db.scalar(select(func.count()).select_from(InstrumentRecord)):
        return
    payload = json.loads((settings.sample_dir / "instruments.json").read_text(encoding="utf-8"))
    for item in payload:
        db.add(InstrumentRecord(pair=item["pair"], convention_json=_json_dumps(item)))
    db.commit()


def _seed_model_registry(db: Session) -> None:
    if db.get(ModelRegistryRecord, "aegis-fx-forward"):
        return
    now = datetime.now(timezone.utc)
    db.add(ModelRegistryRecord(
        id="aegis-fx-forward", name="Aegis FX Forward & NDF", version="aegis-fx-0.1.0",
        status="VALIDATED", owner="LOCAL_MODEL_OWNER",
        approved_use="Explainable local decision support for configured FX Forward/NDF conventions.",
        limitations="No broker execution; imported reference/synthetic data cannot create trade-ready PASS.",
        metrics_json=_json_dumps({"golden_cases": 3, "domain_coverage_target_pct": 90}),
        last_validated_at=now, next_validation_at=now + timedelta(days=90),
    ))
    db.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.local_dir.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        _seed_instruments(db)
        _seed_model_registry(db)
    yield


app = FastAPI(
    title="Aegis Trading Fair Value & Risk API",
    version="0.1.0",
    description="Explainable FX Forward/NDF pricing, risk, data quality and decision journal.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_origin, "http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)

DbSession = Annotated[Session, Depends(get_db)]


def _require_pricing_convention(convention: CurrencyPairConvention) -> None:
    if not convention.validated:
        raise HTTPException(
            status_code=423,
            detail={"code": "CONVENTION_UNVALIDATED", "message": "Cặp tiền bị khóa pricing cho tới khi convention được xác nhận."},
        )


@app.get("/api/v1/health")
async def health(db: DbSession):
    db.execute(text("SELECT 1"))
    ai = await lm_studio_health(settings)
    return {
        "status": "ok",
        "database": "ok",
        "ai": ai,
        "pricing_available": True,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/v1/dashboard")
def dashboard(db: DbSession, pair: str | None = Query(default=None)):
    return build_dashboard(settings, pair.upper() if pair else None, active_snapshot(db))


@app.get("/api/v1/risk/kpis")
def risk_kpis(db: DbSession, pair: str | None = Query(default=None)):
    intelligence = build_dashboard(settings, pair.upper() if pair else None, active_snapshot(db))["risk_intelligence"]
    return {
        "as_of": intelligence["as_of"],
        "mode": intelligence["mode"],
        "summary": intelligence["metric_summary"],
        "categories": intelligence["category_summary"],
        "kpis": intelligence["kpis"],
    }


@app.get("/api/v1/risk/cases")
def risk_cases(db: DbSession, pair: str | None = Query(default=None)):
    intelligence = build_dashboard(settings, pair.upper() if pair else None, active_snapshot(db))["risk_intelligence"]
    return {
        "as_of": intelligence["as_of"],
        "mode": intelligence["mode"],
        "summary": intelligence["case_summary"],
        "cases": intelligence["risk_cases"],
    }


@app.get("/api/v1/instruments")
def list_instruments(db: DbSession):
    records = db.scalars(select(InstrumentRecord).order_by(InstrumentRecord.pair)).all()
    return [json.loads(record.convention_json) for record in records]


@app.post("/api/v1/instruments", status_code=201)
def create_instrument(payload: ConventionInput, db: DbSession):
    try:
        convention = CurrencyPairConvention(
            pair=payload.pair,
            base_currency=payload.base_currency,
            quote_currency=payload.quote_currency,
            validated=payload.validated,
            spot_lag=payload.spot_lag,
            day_count=payload.day_count,
            compounding=payload.compounding,
            business_day_convention=payload.business_day_convention,
            calendar_names=tuple(payload.calendar_names),
            source=payload.source,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if db.scalar(select(InstrumentRecord).where(InstrumentRecord.pair == convention.pair)):
        raise HTTPException(status_code=409, detail="Instrument already exists")
    data = payload.model_dump(mode="json")
    record = InstrumentRecord(pair=convention.pair, convention_json=_json_dumps(data))
    db.add(record)
    db.add(AuditRecord(event_type="INSTRUMENT_CREATED", entity_type="instrument", entity_id=convention.pair, payload_json=_json_dumps(data)))
    db.commit()
    return {"pair": convention.pair, "validated": convention.validated, "pricing_locked": not convention.validated}


@app.post("/api/v1/valuation/fx-forward")
def valuation(request: ValuationRequest):
    try:
        convention, contract, market, costs = build_domain(request)
        _require_pricing_convention(convention)
        findings = evaluate_market_data(convention, contract, market)
        result = price_fx_forward(contract, market, costs)
        decision = evaluate_decision(
            result,
            findings,
            source_kind=market.source_kind,
            risk_per_trade_pct=0,
            worst_stress_loss_pct=0,
            reward_risk=2,
            counterparty_exposure_pct=0,
        )
        return {
            "valuation": result.to_dict(),
            "quality_status": quality_status(findings),
            "quality_findings": jsonable(findings),
            "decision": decision.to_dict(),
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/risk/scenarios")
def scenarios(request: ScenarioRequest):
    try:
        convention, contract, market, _ = build_domain(request)
        _require_pricing_convention(convention)
        shocks = [ScenarioShock(**item.model_dump()) for item in request.scenarios]
        return {"scenarios": [item.to_dict() for item in run_scenarios(contract, market, shocks)]}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/risk/historical")
def calculate_historical_risk(request: HistoricalRiskRequest):
    try:
        convention, contract, market, _ = build_domain(request)
        _require_pricing_convention(convention)
        return historical_risk(contract, market, request.spot_returns, min_observations=request.min_observations).to_dict()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/risk/reverse-stress")
def calculate_reverse_stress(request: ReverseStressRequest):
    try:
        convention, contract, market, _ = build_domain(request)
        _require_pricing_convention(convention)
        return reverse_stress(contract, market, request.loss_limit_quote)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/risk/portfolio")
def calculate_portfolio_risk(request: PortfolioRiskRequest):
    positions = [
        PositionExposure(
            pair=item.pair.upper(),
            base_currency=item.base_currency.upper(),
            quote_currency=item.quote_currency.upper(),
            direction=Direction(item.direction),
            notional_base=item.notional_base,
            spot=item.spot,
            counterparty=item.counterparty,
            tenor=item.tenor,
            settlement_type=SettlementType(item.settlement_type),
            worst_stress_loss_quote=item.worst_stress_loss_quote,
            venue=item.venue,
        )
        for item in request.positions
    ]
    result = aggregate_portfolio(positions)
    checks: dict[str, dict[str, str | bool]] = {}
    if request.max_conservative_stress_loss_quote is not None:
        value = Decimal(result["conservative_worst_stress_loss"])
        checks["conservative_worst_stress_loss"] = {
            "value": str(value),
            "limit": str(request.max_conservative_stress_loss_quote),
            "passed": value <= request.max_conservative_stress_loss_quote,
        }
    if request.max_counterparty_concentration_quote is not None:
        concentration = max((Decimal(value) for value in result["counterparty_concentration"].values()), default=Decimal("0"))
        checks["max_counterparty_concentration"] = {
            "value": str(concentration),
            "limit": str(request.max_counterparty_concentration_quote),
            "passed": concentration <= request.max_counterparty_concentration_quote,
        }
    result["limit_evaluation"] = checks
    result["status"] = "FAIL" if any(not bool(check["passed"]) for check in checks.values()) else "PASS"
    ranked_currency = sorted(result["gross_quote_exposure"].items(), key=lambda item: Decimal(item[1]), reverse=True)
    ranked_counterparty = sorted(result["counterparty_concentration"].items(), key=lambda item: Decimal(item[1]), reverse=True)
    result["hedge_alternatives"] = [
        {
            "action": "REDUCE_CONCENTRATION",
            "scope": ranked_currency[0][0] if ranked_currency else "N/A",
            "rationale": "Giảm gross exposure tại currency bucket lớn nhất.",
            "estimated_effect": "Lower conservative stress; recompute before decision.",
        },
        {
            "action": "DIVERSIFY_COUNTERPARTY",
            "scope": ranked_counterparty[0][0] if ranked_counterparty else "N/A",
            "rationale": "Chuyển bớt exposure khỏi counterparty concentration lớn nhất.",
            "estimated_effect": "Reduces concentration only; no correlation credit assumed.",
        },
        {
            "action": "TENOR_OFFSET_REVIEW",
            "scope": "PORTFOLIO",
            "rationale": "Đánh giá offset theo tenor/settlement type bằng executable quotes.",
            "estimated_effect": "Indicative until separately priced and approved.",
        },
    ]
    return result


@app.get("/api/v1/risk/scenario-templates")
def scenario_templates():
    return [
        {"id": "ORDERLY_RISK_OFF", "name": "Orderly risk-off", "spot_pct": "-0.02", "base_rate_bps": "-25", "quote_rate_bps": "25", "basis_bps": "15", "spread_multiplier": "1.5", "slippage_bps": "5"},
        {"id": "LIQUIDITY_FREEZE", "name": "Liquidity freeze", "spot_pct": "-0.04", "base_rate_bps": "0", "quote_rate_bps": "0", "basis_bps": "50", "spread_multiplier": "4", "slippage_bps": "25"},
        {"id": "POLICY_SURPRISE", "name": "Policy surprise", "spot_pct": "0.03", "base_rate_bps": "75", "quote_rate_bps": "0", "basis_bps": "20", "spread_multiplier": "2", "slippage_bps": "10"},
        {"id": "FIXING_DISRUPTION", "name": "NDF fixing disruption", "spot_pct": "-0.01", "base_rate_bps": "0", "quote_rate_bps": "0", "basis_bps": "35", "spread_multiplier": "3", "slippage_bps": "20"},
    ]


@app.post("/api/v1/decision-support/sizing")
def position_sizing(payload: PositionSizingRequest):
    return calculate_position_sizing(**payload.model_dump())


@app.post("/api/v1/market-data/imports", status_code=201)
async def import_market_data(file: UploadFile = File(...), db: Session = Depends(get_db)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".csv", ".xlsx"}:
        raise HTTPException(status_code=415, detail="Only CSV and XLSX are supported")
    content = await file.read(settings.upload_limit_bytes + 1)
    if len(content) > settings.upload_limit_bytes:
        raise HTTPException(status_code=413, detail="File exceeds 5 MB limit")
    try:
        frame = pd.read_csv(io.BytesIO(content)) if suffix == ".csv" else pd.read_excel(io.BytesIO(content))
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Cannot parse uploaded file") from exc
    missing = sorted(REQUIRED_IMPORT_COLUMNS - set(frame.columns))
    if missing:
        raise HTTPException(status_code=422, detail={"missing_columns": missing})
    known_pairs = db.scalars(select(InstrumentRecord.pair)).all()
    accepted, findings = validate_import_frame(frame, known_pairs=known_pairs)
    stored_name = f"{uuid.uuid4()}{suffix}"
    upload_dir = settings.local_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    (upload_dir / stored_name).write_bytes(content)
    record = MarketImportRecord(
        original_name=Path(file.filename or "upload").name,
        stored_name=stored_name,
        row_count=len(frame),
        accepted_count=accepted,
        rejected_count=len(frame) - accepted,
        findings_json=_json_dumps(findings),
    )
    db.add(record)
    db.flush()
    snapshot = create_snapshot_from_import(
        db, import_id=record.id, original_name=record.original_name, frame=frame, findings=findings
    )
    db.add(AuditRecord(event_type="MARKET_DATA_IMPORTED", entity_type="market_import", entity_id=record.id, payload_json=_json_dumps({"rows": len(frame), "accepted": accepted})))
    db.commit()
    db.refresh(snapshot)
    return {"id": record.id, "rows": len(frame), "accepted": accepted, "rejected": len(frame) - accepted, "findings": findings, "snapshot": snapshot_dict(snapshot)}


def _snapshot_or_404(db: Session, snapshot_id: str) -> MarketSnapshotRecord:
    record = db.get(MarketSnapshotRecord, snapshot_id)
    if not record:
        raise HTTPException(status_code=404, detail="Market snapshot not found")
    return record


@app.get("/api/v1/market-data/snapshots")
def list_market_snapshots(db: DbSession, limit: int = Query(default=50, ge=1, le=200)):
    records = db.scalars(select(MarketSnapshotRecord).order_by(MarketSnapshotRecord.created_at.desc()).limit(limit)).all()
    return [snapshot_dict(item) for item in records]


@app.get("/api/v1/market-data/active")
def get_active_market_snapshot(db: DbSession):
    record = active_snapshot(db)
    return snapshot_dict(record, include_data=True) if record else None


@app.get("/api/v1/market-data/snapshots/{snapshot_id}")
def get_market_snapshot(snapshot_id: str, db: DbSession):
    return snapshot_dict(_snapshot_or_404(db, snapshot_id), include_data=True)


@app.post("/api/v1/market-data/snapshots/{snapshot_id}/approve")
def approve_market_snapshot(snapshot_id: str, payload: SnapshotAction, db: DbSession):
    record = _snapshot_or_404(db, snapshot_id)
    try:
        approve_snapshot(db, record, payload.actor)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.commit()
    db.refresh(record)
    return snapshot_dict(record)


@app.post("/api/v1/market-data/snapshots/{snapshot_id}/activate")
def activate_market_snapshot(snapshot_id: str, payload: SnapshotAction, db: DbSession):
    record = _snapshot_or_404(db, snapshot_id)
    try:
        activate_snapshot(db, record, payload.actor)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    db.commit()
    db.refresh(record)
    return snapshot_dict(record)


@app.post("/api/v1/decisions", status_code=201)
def create_decision(payload: DecisionCreate, db: DbSession):
    record = DecisionRecord(
        instrument=payload.instrument.upper(),
        status=payload.status,
        thesis=payload.thesis,
        invalidation_condition=payload.invalidation_condition,
        horizon=payload.horizon,
        target_rate=str(payload.target_rate) if payload.target_rate is not None else None,
        stop_rate=str(payload.stop_rate) if payload.stop_rate is not None else None,
        snapshot_json=_json_dumps(payload.snapshot),
        result_json=_json_dumps(payload.result),
        model_version=payload.model_version,
        notes=payload.notes,
        decision_type=payload.decision_type,
        confidence=payload.confidence,
        alternative_hypothesis=payload.alternative_hypothesis,
        expected_path=payload.expected_path,
        owner=payload.owner,
        review_date=payload.review_date.isoformat() if payload.review_date else None,
        snapshot_id=payload.snapshot_id,
        policy_version=payload.policy_version,
        approval_status=payload.approval_status,
        risk_acknowledged=payload.risk_acknowledged,
    )
    db.add(record)
    db.flush()
    db.add(AuditRecord(event_type="DECISION_CREATED", entity_type="decision", entity_id=record.id, payload_json=_json_dumps({"status": record.status, "instrument": record.instrument})))
    db.commit()
    db.refresh(record)
    return _record_to_dict(record)


@app.get("/api/v1/decisions")
def list_decisions(db: DbSession, limit: int = Query(default=50, ge=1, le=200)):
    records = db.scalars(select(DecisionRecord).order_by(DecisionRecord.created_at.desc()).limit(limit)).all()
    return [_record_to_dict(record) for record in records]


@app.get("/api/v1/decisions/analytics")
def decision_analytics(db: DbSession):
    records = db.scalars(select(DecisionRecord).order_by(DecisionRecord.created_at)).all()
    status_distribution = {status: 0 for status in ("PASS", "WARN", "FAIL")}
    model_errors_bps: list[Decimal] = []
    realized_edge_deltas_bps: list[Decimal] = []
    band_hits = 0
    completed = 0
    reason_counts: dict[str, int] = {}
    for record in records:
        status_distribution[record.status] = status_distribution.get(record.status, 0) + 1
        result = json.loads(record.result_json)
        decision = result.get("decision") or {}
        for reason in decision.get("reasons") or []:
            key = str(reason).split(":", 1)[0][:80]
            reason_counts[key] = reason_counts.get(key, 0) + 1
        if record.outcome_rate is None:
            continue
        valuation_result = result.get("valuation") or {}
        opportunity = valuation_result.get("opportunity") or {}
        try:
            outcome = Decimal(record.outcome_rate)
            fair = Decimal(str(valuation_result["fair_forward"]))
            low = Decimal(str(valuation_result["fair_value_low"]))
            high = Decimal(str(valuation_result["fair_value_high"]))
            entry = Decimal(str(opportunity["market_entry"]))
            expected_edge = Decimal(str(opportunity["executable_edge_bps"]))
            direction = str(opportunity.get("direction", "LONG_BASE"))
        except (KeyError, ValueError, ArithmeticError):
            continue
        completed += 1
        if low <= outcome <= high:
            band_hits += 1
        if fair:
            model_errors_bps.append(abs(outcome - fair) / abs(fair) * Decimal("10000"))
            sign = Decimal("1") if direction == "LONG_BASE" else Decimal("-1")
            realized_edge = sign * (outcome - entry) / abs(fair) * Decimal("10000")
            realized_edge_deltas_bps.append(realized_edge - expected_edge)

    def average(values: list[Decimal]) -> str | None:
        return str(sum(values, Decimal("0")) / Decimal(len(values))) if values else None

    return {
        "total_cases": len(records),
        "completed_cases": completed,
        "status_distribution": status_distribution,
        "average_model_error_bps": average(model_errors_bps),
        "average_realized_minus_expected_edge_bps": average(realized_edge_deltas_bps),
        "fair_value_band_coverage_pct": str(Decimal(band_hits) / Decimal(completed) * Decimal("100")) if completed else None,
        "top_reason_codes": dict(sorted(reason_counts.items(), key=lambda item: (-item[1], item[0]))[:10]),
        "availability": "AVAILABLE" if completed else "UNAVAILABLE",
        "decision_completion_pct": str(Decimal(completed) / Decimal(len(records)) * Decimal("100")) if records else "0",
        "review_due_cases": sum(bool(record.review_date and record.review_date <= datetime.now(timezone.utc).date().isoformat() and record.outcome_rate is None) for record in records),
        "confidence_average": str(sum((Decimal(record.confidence) for record in records), Decimal("0")) / Decimal(len(records))) if records else None,
    }


def _decision_or_404(db: Session, decision_id: str) -> DecisionRecord:
    record = db.get(DecisionRecord, decision_id)
    if not record:
        raise HTTPException(status_code=404, detail="Decision not found")
    return record


@app.get("/api/v1/decisions/{decision_id}")
def get_decision(decision_id: str, db: DbSession):
    return _record_to_dict(_decision_or_404(db, decision_id))


@app.post("/api/v1/decisions/{decision_id}/outcome")
def update_decision_outcome(decision_id: str, payload: DecisionOutcome, db: DbSession):
    record = _decision_or_404(db, decision_id)
    record.outcome_rate = str(payload.outcome_rate)
    record.outcome_pnl = str(payload.outcome_pnl)
    record.notes = payload.notes or record.notes
    db.add(AuditRecord(event_type="DECISION_OUTCOME_RECORDED", entity_type="decision", entity_id=record.id, payload_json=payload.model_dump_json()))
    db.commit()
    db.refresh(record)
    return _record_to_dict(record)


@app.get("/api/v1/decisions/{decision_id}/replay")
def replay_decision(decision_id: str, db: DbSession):
    record = _decision_or_404(db, decision_id)
    return {"decision_id": record.id, "snapshot": json.loads(record.snapshot_json), "stored_result": json.loads(record.result_json), "model_version": record.model_version, "reproducible": True}


@app.get("/api/v1/decisions/{decision_id}/export.json")
def export_decision_json(decision_id: str, db: DbSession):
    return JSONResponse(_record_to_dict(_decision_or_404(db, decision_id)), headers={"Content-Disposition": f'attachment; filename="aegis-decision-{decision_id}.json"'})


@app.get("/api/v1/decisions/{decision_id}/export.csv")
def export_decision_csv(decision_id: str, db: DbSession):
    record = _decision_or_404(db, decision_id)
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["id", "instrument", "status", "horizon", "target_rate", "stop_rate", "outcome_rate", "outcome_pnl", "model_version", "created_at"])
    writer.writerow([record.id, record.instrument, record.status, record.horizon, record.target_rate, record.stop_rate, record.outcome_rate, record.outcome_pnl, record.model_version, record.created_at.isoformat()])
    return PlainTextResponse(buffer.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="aegis-decision-{decision_id}.csv"'})


@app.get("/api/v1/reports/{decision_id}.html", response_class=HTMLResponse)
def printable_report(decision_id: str, db: DbSession):
    record = _decision_or_404(db, decision_id)
    data = _record_to_dict(record)
    payload = json.dumps(data, ensure_ascii=False, indent=2)
    return HTMLResponse(
        f"""<!doctype html><html lang='vi'><head><meta charset='utf-8'><title>Aegis Decision {record.id}</title>
        <style>body{{font-family:Arial,sans-serif;max-width:900px;margin:40px auto;color:#14213d}}pre{{white-space:pre-wrap;background:#f3f5f8;padding:20px}}.badge{{display:inline-block;padding:6px 12px;border:1px solid #334155}}</style></head>
        <body><h1>Aegis Decision Evidence</h1><p class='badge'>{html.escape(record.status)}</p><h2>{html.escape(record.instrument)}</h2>
        <p><strong>Thesis:</strong> {html.escape(record.thesis)}</p><p><strong>Invalidation:</strong> {html.escape(record.invalidation_condition)}</p>
        <p>Decision support, not investment advice.</p><pre>{payload}</pre><script>window.addEventListener('load',()=>{{}})</script></body></html>"""
    )


@app.get("/api/v1/reports/operating-scorecard")
def operating_scorecard(db: DbSession):
    now = datetime.now(timezone.utc)
    decisions = db.scalars(select(DecisionRecord)).all()
    completed = [item for item in decisions if item.outcome_rate is not None]
    complete_evidence = [item for item in decisions if item.alternative_hypothesis and item.expected_path and item.review_date and item.owner]
    failed = [item for item in decisions if item.status == "FAIL"]
    snapshots = db.scalars(select(MarketSnapshotRecord)).all()
    blocked_snapshots = sum(bool(json.loads(item.quality_summary_json).get("critical") or json.loads(item.quality_summary_json).get("high")) for item in snapshots)
    override_total = db.scalar(select(func.count()).select_from(RiskOverrideRecord)) or 0
    override_pending = db.scalar(select(func.count()).select_from(RiskOverrideRecord).where(RiskOverrideRecord.status == "REQUESTED")) or 0
    return {
        "as_of": now.isoformat(),
        "measurement_notice": "Operational proxies only; no guaranteed profit or causality claim.",
        "metrics": {
            "decision_cases": len(decisions),
            "outcome_completion_pct": str(Decimal(len(completed)) / Decimal(len(decisions)) * Decimal("100")) if decisions else "0",
            "evidence_completeness_pct": str(Decimal(len(complete_evidence)) / Decimal(len(decisions)) * Decimal("100")) if decisions else "0",
            "fail_interception_cases": len(failed),
            "data_incidents_contained": blocked_snapshots,
            "snapshot_versions": len(snapshots),
            "active_snapshot_available": active_snapshot(db) is not None,
            "risk_override_total": override_total,
            "risk_override_pending": override_pending,
        },
        "value_formulas": {
            "rework_hours_avoided": "replay_or_export_count * measured_manual_baseline_hours",
            "review_time_saved": "manual_baseline_review_minutes - decision_command_review_minutes",
            "risk_breach_interception_rate": "pre-approval breaches stopped / total breaches detected",
            "data_incident_containment_rate": "invalid snapshots not activated / invalid snapshots",
        },
    }


@app.get("/api/v1/reports/{decision_id}.pdf")
def pdf_report(decision_id: str, db: DbSession):
    record = _decision_or_404(db, decision_id)
    content = build_decision_pdf(_record_to_dict(record))
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="aegis-decision-{decision_id}.pdf"'},
    )


def _override_dict(record: RiskOverrideRecord) -> dict[str, Any]:
    effective_status = "EXPIRED" if _as_utc(record.expires_at) < datetime.now(timezone.utc) and record.status == "APPROVED" else record.status
    return {
        "id": record.id, "decision_id": record.decision_id, "instrument": record.instrument,
        "limit_name": record.limit_name, "reason": record.reason, "owner": record.owner,
        "approver": record.approver, "status": effective_status, "expires_at": _as_utc(record.expires_at).isoformat(),
        "policy_version": record.policy_version, "created_at": record.created_at.isoformat(),
    }


@app.get("/api/v1/risk/overrides")
def list_risk_overrides(db: DbSession):
    records = db.scalars(select(RiskOverrideRecord).order_by(RiskOverrideRecord.created_at.desc()).limit(200)).all()
    return [_override_dict(item) for item in records]


@app.post("/api/v1/risk/overrides", status_code=201)
def request_risk_override(payload: RiskOverrideCreate, db: DbSession):
    expires_at = payload.expires_at.astimezone(timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="Override expiry must be in the future")
    record = RiskOverrideRecord(
        decision_id=payload.decision_id, instrument=payload.instrument.upper(), limit_name=payload.limit_name,
        reason=payload.reason, owner=payload.owner, expires_at=expires_at, policy_version=payload.policy_version,
    )
    db.add(record)
    db.flush()
    db.add(AuditRecord(event_type="RISK_OVERRIDE_REQUESTED", entity_type="risk_override", entity_id=record.id, payload_json=payload.model_dump_json()))
    db.commit()
    db.refresh(record)
    return _override_dict(record)


@app.post("/api/v1/risk/overrides/{override_id}/review")
def review_risk_override(override_id: str, payload: RiskOverrideReview, db: DbSession):
    record = db.get(RiskOverrideRecord, override_id)
    if not record:
        raise HTTPException(status_code=404, detail="Risk override not found")
    if record.owner.casefold() == payload.approver.casefold():
        raise HTTPException(status_code=409, detail="Four-eyes control: requester cannot approve own override")
    if _as_utc(record.expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=409, detail="Risk override has expired")
    record.status = payload.status
    record.approver = payload.approver
    db.add(AuditRecord(event_type=f"RISK_OVERRIDE_{payload.status}", entity_type="risk_override", entity_id=record.id, payload_json=payload.model_dump_json()))
    db.commit()
    db.refresh(record)
    return _override_dict(record)


def _model_dict(record: ModelRegistryRecord) -> dict[str, Any]:
    return {
        "id": record.id, "name": record.name, "version": record.version, "status": record.status,
        "owner": record.owner, "approved_use": record.approved_use, "limitations": record.limitations,
        "metrics": json.loads(record.metrics_json),
        "last_validated_at": record.last_validated_at.isoformat() if record.last_validated_at else None,
        "next_validation_at": record.next_validation_at.isoformat() if record.next_validation_at else None,
    }


@app.get("/api/v1/models")
def list_models(db: DbSession):
    return [_model_dict(item) for item in db.scalars(select(ModelRegistryRecord).order_by(ModelRegistryRecord.id)).all()]


@app.post("/api/v1/models", status_code=201)
def register_model(payload: ModelRegistryInput, db: DbSession):
    if db.get(ModelRegistryRecord, payload.id):
        raise HTTPException(status_code=409, detail="Model id already exists")
    record = ModelRegistryRecord(
        id=payload.id, name=payload.name, version=payload.version, status=payload.status, owner=payload.owner,
        approved_use=payload.approved_use, limitations=payload.limitations, metrics_json=_json_dumps(payload.metrics),
        last_validated_at=payload.last_validated_at, next_validation_at=payload.next_validation_at,
    )
    db.add(record)
    db.add(AuditRecord(event_type="MODEL_REGISTERED", entity_type="model", entity_id=record.id, payload_json=payload.model_dump_json()))
    db.commit()
    db.refresh(record)
    return _model_dict(record)


def _event_dict(record: OfficialEventRecord) -> dict[str, Any]:
    return {
        "id": record.id, "source": record.source, "title": record.title, "url": record.url,
        "currencies": json.loads(record.currencies_json), "event_type": record.event_type,
        "starts_at": record.starts_at.isoformat(), "materiality": record.materiality, "status": record.status,
    }


@app.get("/api/v1/context/events")
def list_official_events(db: DbSession, currency: str | None = None):
    records = db.scalars(select(OfficialEventRecord).order_by(OfficialEventRecord.starts_at).limit(500)).all()
    items = [_event_dict(item) for item in records]
    return [item for item in items if not currency or currency.upper() in item["currencies"]]


@app.post("/api/v1/context/events", status_code=201)
def create_official_event(payload: OfficialEventInput, db: DbSession):
    record = OfficialEventRecord(
        source=payload.source, title=payload.title, url=payload.url,
        currencies_json=_json_dumps([item.upper() for item in payload.currencies]), event_type=payload.event_type,
        starts_at=payload.starts_at.astimezone(timezone.utc), materiality=payload.materiality, status=payload.status,
    )
    db.add(record)
    db.flush()
    db.add(AuditRecord(event_type="OFFICIAL_EVENT_CREATED", entity_type="official_event", entity_id=record.id, payload_json=payload.model_dump_json()))
    db.commit()
    db.refresh(record)
    return _event_dict(record)


@app.get("/api/v1/alerts")
def operational_alerts(db: DbSession):
    now = datetime.now(timezone.utc)
    snapshot = active_snapshot(db)
    alerts: list[dict[str, Any]] = []
    if snapshot is None:
        alerts.append({"severity": "HIGH", "code": "NO_ACTIVE_SNAPSHOT", "message": "Dashboard đang dùng sample SIMULATION."})
    else:
        rows = json.loads(snapshot.data_json)
        expired = sum(bool(row.get("expires_at") and datetime.fromisoformat(str(row["expires_at"]).replace("Z", "+00:00")) <= now) for row in rows)
        if expired:
            alerts.append({"severity": "CRITICAL", "code": "STALE_ACTIVE_DATA", "message": f"{expired} observation trong active snapshot đã hết hạn."})
    pending_overrides = db.scalar(select(func.count()).select_from(RiskOverrideRecord).where(RiskOverrideRecord.status == "REQUESTED")) or 0
    if pending_overrides:
        alerts.append({"severity": "MEDIUM", "code": "OVERRIDE_PENDING", "message": f"{pending_overrides} risk override đang chờ four-eyes review."})
    due_outcomes = db.scalar(select(func.count()).select_from(DecisionRecord).where(DecisionRecord.review_date <= now.date().isoformat(), DecisionRecord.outcome_rate.is_(None))) or 0
    if due_outcomes:
        alerts.append({"severity": "MEDIUM", "code": "OUTCOME_DUE", "message": f"{due_outcomes} decision đến hạn review outcome."})
    future_events = db.scalars(select(OfficialEventRecord).where(OfficialEventRecord.starts_at >= now, OfficialEventRecord.starts_at <= now + timedelta(hours=48), OfficialEventRecord.materiality.in_(["HIGH", "CRITICAL"]))).all()
    for event in future_events:
        alerts.append({"severity": event.materiality, "code": "OFFICIAL_EVENT_AHEAD", "message": f"{event.source}: {event.title}", "starts_at": event.starts_at.isoformat()})
    return {"as_of": now.isoformat(), "count": len(alerts), "alerts": alerts}


@app.post("/api/v1/context/news/refresh")
async def refresh_news(db: DbSession):
    records = await fetch_official_feeds()
    records.extend(await fetch_gdelt(settings.news_query))
    inserted = 0
    for item in records:
        if db.scalar(select(NewsRecord).where(NewsRecord.url == item["url"])):
            continue
        db.add(NewsRecord(**item))
        inserted += 1
    db.commit()
    return {"discovered": len(records), "inserted": inserted, "sources": [name for name, _ in OFFICIAL_FEEDS] + ["GDELT"]}


@app.get("/api/v1/context/news")
def list_news(db: DbSession, limit: int = Query(default=50, ge=1, le=200)):
    records = db.scalars(select(NewsRecord).order_by(NewsRecord.published_at.desc().nullslast(), NewsRecord.retrieved_at.desc()).limit(limit)).all()
    return [_news_to_dict(record) for record in records]


@app.post("/api/v1/context/news/{news_id}/analyze")
async def analyze_news_record(news_id: str, db: DbSession):
    record = db.get(NewsRecord, news_id)
    if not record:
        raise HTTPException(status_code=404, detail="News record not found")
    try:
        analysis = await analyze_news(settings, title=record.title, snippet=record.snippet, url=record.url)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    record.analysis_json = analysis.model_dump_json()
    db.add(AuditRecord(event_type="NEWS_ANALYZED", entity_type="news", entity_id=record.id, payload_json=_json_dumps({"model": settings.lm_studio_model or "auto"})))
    db.commit()
    return analysis


@app.get("/api/v1/context/sources")
def context_sources():
    return source_catalog()


@app.get("/api/v1/context/macro/new-york-fed")
async def macro_new_york_fed():
    try:
        return await new_york_fed_latest_rates()
    except Exception as exc:
        raise HTTPException(status_code=502, detail="New York Fed source unavailable") from exc


@app.get("/api/v1/context/macro/ecb")
async def macro_ecb(flow_ref: str, key: str, start_period: str | None = None):
    try:
        return await ecb_data(flow_ref, key, start_period=start_period)
    except Exception as exc:
        raise HTTPException(status_code=502, detail="ECB source unavailable") from exc


@app.get("/api/v1/context/macro/fred/{series_id}")
async def macro_fred(series_id: str):
    try:
        return await fred_series(series_id, settings.fred_api_key)
    except Exception as exc:
        raise HTTPException(status_code=502, detail="FRED source unavailable") from exc


@app.exception_handler(Exception)
async def unhandled_exception(_request, exc: Exception):
    return JSONResponse(status_code=500, content={"detail": "Internal error", "type": type(exc).__name__})
