from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from aegis_domain.data_quality import evaluate_market_data, quality_status
from aegis_domain.decision import evaluate_decision
from aegis_domain.models import (
    CostAssumptions,
    CurrencyPairConvention,
    Direction,
    FxContractSpec,
    MarketDataSnapshot,
    NdfSettlementSpec,
    SettlementType,
    SourceKind,
    jsonable,
)
from aegis_domain.portfolio import PositionExposure, aggregate_portfolio
from aegis_domain.pricing import price_fx_forward
from aegis_domain.risk import default_scenarios, historical_risk, reverse_stress, run_scenarios

from .adapters.macro import source_catalog
from .config import Settings
from .decision_intelligence import build_decision_command
from .risk_metrics import build_risk_intelligence


@dataclass(slots=True)
class SampleCalculation:
    convention: CurrencyPairConvention
    contract: FxContractSpec
    market: MarketDataSnapshot
    valuation: Any
    findings: tuple
    decision: Any
    scenarios: tuple
    historical: Any


def _load_conventions(path: Path) -> dict[str, CurrencyPairConvention]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    result: dict[str, CurrencyPairConvention] = {}
    for item in payload:
        result[item["pair"]] = CurrencyPairConvention(
            pair=item["pair"],
            base_currency=item["base_currency"],
            quote_currency=item["quote_currency"],
            validated=item["validated"],
            spot_lag=item.get("spot_lag", 2),
            day_count=item.get("day_count", "ACT/365F"),
            compounding=item.get("compounding", "SIMPLE"),
            business_day_convention=item.get("business_day_convention", "MODIFIED_FOLLOWING"),
            calendar_names=tuple(item.get("calendar_names", [])),
            base_curve_id=item.get("base_curve_id", ""),
            quote_curve_id=item.get("quote_curve_id", ""),
            source="Aegis golden convention set",
        )
    return result


def _synthetic_returns(count: int = 520) -> list[Decimal]:
    values: list[Decimal] = []
    for index in range(count):
        cyclical = math.sin(index * 0.31) * 0.0032 + math.cos(index * 0.071) * 0.0017
        shock = -0.024 if index in {87, 241, 412} else (0.018 if index in {155, 333} else 0.0)
        values.append(Decimal(str(cyclical + shock)))
    return values


def _parse_timestamp(value: Any, fallback: datetime) -> datetime:
    if not value:
        return fallback
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _sample_rows(settings: Settings) -> list[dict[str, Any]]:
    with (settings.sample_dir / "market_quotes.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _sample_calculations(settings: Settings, rows: list[dict[str, Any]] | None = None, *, preserve_timestamps: bool = False) -> list[SampleCalculation]:
    conventions = _load_conventions(settings.sample_dir / "instruments.json")
    now = datetime.now(timezone.utc)
    today = now.date()
    results: list[SampleCalculation] = []
    for row in rows or _sample_rows(settings):
            if row.get("pair") not in conventions:
                continue
            convention = conventions[row["pair"]]
            tenor_days = {"1M": 30, "3M": 90, "6M": 180, "12M": 365}.get(row["tenor"], 90)
            value_date = today + timedelta(days=2)
            maturity = value_date + timedelta(days=tenor_days)
            settlement_type = SettlementType(row["settlement_type"])
            ndf = None
            if settlement_type is SettlementType.NDF:
                ndf = NdfSettlementSpec(
                    settlement_currency=convention.base_currency,
                    fixing_source="VND FX (VND02)",
                    fixing_date=maturity - timedelta(days=2),
                    settlement_date=maturity,
                )
            account_equity = {"VND": Decimal("2000000000"), "USD": Decimal("500000"), "JPY": Decimal("50000000")}.get(convention.quote_currency, Decimal("1000000"))
            forward_mid = (Decimal(row["forward_bid"]) + Decimal(row["forward_ask"])) / Decimal("2")
            contract = FxContractSpec(
                convention=convention,
                direction=Direction(row["direction"]),
                notional_base=Decimal("100000"),
                contract_rate=forward_mid,
                trade_date=today,
                value_date=value_date,
                maturity_date=maturity,
                settlement_type=settlement_type,
                ndf=ndf,
                counterparty="Sample Bank A",
                fees_quote=Decimal("500000") if convention.quote_currency == "VND" else Decimal("25"),
                collateral_quote=account_equity * Decimal("0.1"),
                account_equity_quote=account_equity,
            )
            observed_at = _parse_timestamp(row.get("observed_at"), now - timedelta(minutes=2)) if preserve_timestamps else now - timedelta(minutes=2)
            ingested_at = _parse_timestamp(row.get("ingested_at"), now - timedelta(minutes=1)) if preserve_timestamps else now - timedelta(minutes=1)
            effective_at = _parse_timestamp(row.get("effective_at"), observed_at) if preserve_timestamps else now - timedelta(minutes=2)
            expires_at = _parse_timestamp(row.get("expires_at"), now + timedelta(minutes=28)) if preserve_timestamps else now + timedelta(minutes=28)
            market = MarketDataSnapshot(
                pair=row["pair"],
                spot_bid=Decimal(row["spot_bid"]),
                spot_ask=Decimal(row["spot_ask"]),
                forward_bid=Decimal(row["forward_bid"]),
                forward_ask=Decimal(row["forward_ask"]),
                base_discount_factor=Decimal(row["base_discount_factor"]),
                quote_discount_factor=Decimal(row["quote_discount_factor"]),
                basis_bps=Decimal(str(row.get("basis_bps") or "0")),
                liquidity_bps=Decimal(str(row.get("liquidity_bps") or "0")),
                cross_source_dispersion_bps=Decimal(str(row.get("dispersion_bps") or row.get("cross_source_dispersion_bps") or "0")),
                observed_at=observed_at,
                ingested_at=ingested_at,
                effective_at=effective_at,
                expires_at=expires_at,
                source_kind=SourceKind(str(row.get("source_kind") or "SYNTHETIC").upper()),
                source_name=str(row.get("source_name") or "User import"),
                source_url=row.get("source_url") or None,
                tenor=row["tenor"],
            )
            costs = CostAssumptions(slippage_bps=Decimal("2"), funding_bps=Decimal("1.5"), other_cost_bps=Decimal("0.5"))
            valuation = price_fx_forward(contract, market, costs)
            findings = evaluate_market_data(convention, contract, market, now=now)
            scenarios = run_scenarios(contract, market, default_scenarios())
            worst_loss = max(Decimal("0"), max((-item.pnl_change_quote for item in scenarios), default=Decimal("0")))
            worst_pct = worst_loss / account_equity * Decimal("100") if account_equity else Decimal("0")
            decision = evaluate_decision(
                valuation,
                findings,
                source_kind=market.source_kind,
                risk_per_trade_pct=Decimal("0.8"),
                worst_stress_loss_pct=worst_pct,
                reward_risk=Decimal("2.4"),
                counterparty_exposure_pct=Decimal("5"),
            )
            historical = historical_risk(contract, market, _synthetic_returns())
            results.append(SampleCalculation(convention, contract, market, valuation, findings, decision, scenarios, historical))
    return results


def _pnl_curve(calc: SampleCalculation) -> list[dict[str, str]]:
    result: list[dict[str, str]] = []
    for index in range(21):
        shock = Decimal("-0.10") + Decimal(index) * Decimal("0.01")
        spot = calc.market.spot_mid * (Decimal("1") + shock)
        gross = calc.contract.direction.sign * calc.contract.notional_base * (spot - calc.contract.contract_rate)
        result.append({"spot": str(spot), "gross_pnl": str(gross), "net_pnl": str(gross - calc.contract.fees_quote), "shock_pct": str(shock * Decimal("100"))})
    return result


def _fair_curve(calc: SampleCalculation) -> list[dict[str, str]]:
    base_years = max(float(calc.contract.time_to_maturity_years), 1 / 365)
    base_rate = -math.log(float(calc.market.base_discount_factor)) / base_years
    quote_rate = -math.log(float(calc.market.quote_discount_factor)) / base_years
    points: list[dict[str, str]] = []
    for tenor, years in (("1M", 1 / 12), ("3M", 0.25), ("6M", 0.5), ("12M", 1.0)):
        fair = float(calc.market.spot_mid) * math.exp((quote_rate - base_rate) * years)
        band = fair * float(calc.market.liquidity_bps + calc.market.cross_source_dispersion_bps + Decimal("2")) / 10000
        market = fair + math.sin(years * 8) * band * 0.8
        points.append({"tenor": tenor, "market": str(market), "fair": str(fair), "low": str(fair - band), "high": str(fair + band)})
    return points


def build_dashboard(settings: Settings, selected_pair: str | None = None, snapshot: Any | None = None) -> dict[str, Any]:
    snapshot_rows = json.loads(snapshot.data_json) if snapshot is not None else None
    calculations = _sample_calculations(settings, snapshot_rows, preserve_timestamps=snapshot is not None)
    if not calculations:
        calculations = _sample_calculations(settings)
        snapshot = None
    selected = next((item for item in calculations if item.convention.pair == selected_pair), calculations[0])
    as_of = datetime.now(timezone.utc)
    mode = snapshot.mode if snapshot is not None else "SIMULATION"
    instruments: list[dict[str, Any]] = []
    positions: list[PositionExposure] = []
    for calc in calculations:
        worst_loss = max(Decimal("0"), max((-item.pnl_change_quote for item in calc.scenarios), default=Decimal("0")))
        instruments.append(
            {
                "pair": calc.convention.pair,
                "tenor": calc.market.tenor,
                "settlement_type": calc.contract.settlement_type.value,
                "bid": str(calc.market.forward_bid),
                "ask": str(calc.market.forward_ask),
                "mid": str(calc.market.forward_mid),
                "fair_value": str(calc.valuation.fair_forward),
                "edge_bps": str(calc.valuation.opportunity.executable_edge_bps),
                "position": calc.contract.direction.value,
                "pnl": str(calc.valuation.present_value_quote),
                "status": calc.decision.status.value,
                "quality": quality_status(calc.findings),
                "updated_at": calc.market.observed_at.isoformat(),
                "source_kind": calc.market.source_kind.value,
            }
        )
        positions.append(
            PositionExposure(
                pair=calc.convention.pair,
                base_currency=calc.convention.base_currency,
                quote_currency=calc.convention.quote_currency,
                direction=calc.contract.direction,
                notional_base=calc.contract.notional_base,
                spot=calc.market.spot_mid,
                counterparty=calc.contract.counterparty,
                tenor=calc.market.tenor,
                settlement_type=calc.contract.settlement_type,
                worst_stress_loss_quote=worst_loss,
            )
        )
    loss_limit = selected.contract.account_equity_quote * Decimal("0.03")
    risk_intelligence = build_risk_intelligence(selected, calculations, as_of=as_of)
    portfolio_summary = aggregate_portfolio(positions)
    largest_concentration = max(risk_intelligence.get("concentrations", []), key=lambda item: Decimal(str(item.get("share_pct", "0"))), default=None)
    return jsonable(
        {
            "as_of": as_of,
            "mode": mode,
            "disclaimer": "Decision support, not investment advice." + (" Synthetic/reference data is not trade-ready." if mode == "SIMULATION" else " Active governed market snapshot."),
            "active_snapshot": ({
                "id": snapshot.id, "name": snapshot.name, "status": snapshot.status, "mode": snapshot.mode,
                "activated_at": snapshot.activated_at, "quality_summary": json.loads(snapshot.quality_summary_json),
            } if snapshot is not None else None),
            "selected_pair": selected.convention.pair,
            "instruments": instruments,
            "summary": {
                "decision": selected.decision,
                "valuation": selected.valuation,
                "market": selected.market,
                "contract": selected.contract,
                "quality_status": quality_status(selected.findings),
                "quality_findings": selected.findings,
            },
            "charts": {
                "fair_curve": _fair_curve(selected),
                "pnl_curve": _pnl_curve(selected),
                "scenarios": [item.to_dict() for item in selected.scenarios],
            },
            "historical_risk": selected.historical,
            "reverse_stress": reverse_stress(selected.contract, selected.market, loss_limit),
            "portfolio": portfolio_summary,
            "hedge_alternatives": [
                {"action": "REDUCE_CONCENTRATION", "scope": (largest_concentration or {}).get("name", "PORTFOLIO"), "rationale": "Giảm bucket có concentration share lớn nhất; reprice bằng executable quote trước khi quyết định.", "impact": "Lower gross and conservative stress"},
                {"action": "DIVERSIFY_COUNTERPARTY", "scope": "COUNTERPARTY", "rationale": "Phân bổ lại exposure; không ghi nhận correlation/diversification credit chưa được validate.", "impact": "Lower single-name concentration"},
                {"action": "TENOR_OFFSET_REVIEW", "scope": selected.market.tenor, "rationale": "So sánh roll/offset theo tenor và settlement type trong Scenario Studio.", "impact": "Potential PV01 and liquidity reduction"},
            ],
            "risk_intelligence": risk_intelligence,
            "decision_command": build_decision_command(selected, risk_intelligence, mode),
            "source_catalog": source_catalog(),
            "context_preview": [
                {"source": "SBV", "title": "Adapter sẵn sàng cho central rate và policy context", "status": "REFERENCE_ONLY"},
                {"source": "New York Fed", "title": "Adapter sẵn sàng cho SOFR/reference rates", "status": "REFERENCE_ONLY"},
                {"source": "LM Studio", "title": "AI optional; không ảnh hưởng pricing/risk", "status": "OPTIONAL"},
            ],
        }
    )
