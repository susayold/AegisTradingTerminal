from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from aegis_domain.data_quality import evaluate_market_data, quality_status
from aegis_domain.decision import evaluate_decision
from aegis_domain.models import DecisionStatus, Severity, SourceKind
from aegis_domain.pricing import price_fx_forward


def test_clean_user_market_passes_quality(convention, contract, market):
    findings = evaluate_market_data(convention, contract, market, now=market.observed_at + timedelta(minutes=1))
    assert findings == ()
    assert quality_status(findings) == "PASS"


def test_synthetic_is_warning(convention, contract, market):
    synthetic = replace(market, source_kind=SourceKind.SYNTHETIC)
    findings = evaluate_market_data(convention, contract, synthetic, now=synthetic.observed_at + timedelta(minutes=1))
    assert any(item.code == "SYNTHETIC_DATA" and item.severity is Severity.MEDIUM for item in findings)
    assert quality_status(findings) == "WARN"


def test_stale_and_crossed_market_fails(convention, contract, market):
    stale = replace(market, spot_bid=Decimal("25020"), spot_ask=Decimal("25010"), expires_at=market.observed_at)
    findings = evaluate_market_data(convention, contract, stale, now=market.observed_at + timedelta(minutes=1))
    codes = {item.code for item in findings}
    assert {"SPOT_CROSSED", "STALE_DATA"}.issubset(codes)
    assert quality_status(findings) == "FAIL"


def test_synthetic_never_trade_ready(convention, contract, market):
    synthetic = replace(market, source_kind=SourceKind.SYNTHETIC)
    valuation = price_fx_forward(contract, synthetic)
    findings = evaluate_market_data(convention, contract, synthetic, now=synthetic.observed_at + timedelta(minutes=1))
    result = evaluate_decision(
        valuation,
        findings,
        source_kind=SourceKind.SYNTHETIC,
        risk_per_trade_pct="0.5",
        worst_stress_loss_pct="1",
        reward_risk="3",
        counterparty_exposure_pct="5",
    )
    assert result.status in {DecisionStatus.WARN, DecisionStatus.FAIL}
    assert result.trade_ready is False


def test_risk_breach_is_fail(contract, market):
    valuation = price_fx_forward(contract, market)
    result = evaluate_decision(
        valuation,
        (),
        source_kind=SourceKind.USER,
        risk_per_trade_pct="2",
        worst_stress_loss_pct="4",
        reward_risk="1",
        counterparty_exposure_pct="20",
    )
    assert result.status is DecisionStatus.FAIL
    assert all(not bool(check["passed"]) for check in result.limit_checks.values())

