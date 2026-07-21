from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest

from aegis_domain.data_quality import evaluate_market_data, quality_status
from aegis_domain.decision import evaluate_decision
from aegis_domain.models import (
    CurrencyPairConvention,
    DataQualityFinding,
    DecisionStatus,
    Direction,
    NdfSettlementSpec,
    SettlementType,
    Severity,
    SourceKind,
    jsonable,
    utc_now,
)
from aegis_domain.pricing import ndf_cash_settlement, price_fx_forward
from aegis_domain.risk import ScenarioShock, default_scenarios, historical_risk, reverse_stress


def test_all_market_quality_guards_are_reported(convention, contract, market):
    unvalidated = replace(convention, validated=False)
    zero_tenor = replace(contract, convention=unvalidated, maturity_date=contract.value_date)
    now = market.observed_at + timedelta(minutes=1)
    broken = replace(
        market,
        pair="EUR/USD",
        spot_bid=Decimal("1"),
        spot_ask=Decimal("-1"),
        forward_bid=Decimal("1"),
        forward_ask=Decimal("-2"),
        base_discount_factor=Decimal("0"),
        quote_discount_factor=Decimal("2"),
        observed_at=now + timedelta(minutes=1),
        ingested_at=now,
        effective_at=now + timedelta(minutes=2),
        expires_at=now,
        cross_source_dispersion_bps=Decimal("100"),
        liquidity_bps=Decimal("50"),
        source_kind=SourceKind.OFFICIAL,
    )
    findings = evaluate_market_data(unvalidated, zero_tenor, broken, now=now)
    codes = {item.code for item in findings}
    assert {
        "PAIR_MISMATCH",
        "CONVENTION_UNVALIDATED",
        "NON_POSITIVE_QUOTE",
        "SPOT_CROSSED",
        "FORWARD_CROSSED",
        "BASE_DF_INVALID",
        "QUOTE_DF_INVALID",
        "FUTURE_TIMESTAMP",
        "STALE_DATA",
        "INGESTION_ORDER",
        "EFFECTIVE_AFTER_EXPIRY",
        "SOURCE_CONFLICT_CRITICAL",
        "LOW_LIQUIDITY",
        "REFERENCE_NOT_EXECUTABLE",
        "NON_POSITIVE_TENOR",
    }.issubset(codes)
    assert quality_status(findings) == "FAIL"


def test_noncritical_reference_conflict_is_warn(convention, contract, market):
    reference = replace(
        market,
        source_kind=SourceKind.PUBLIC,
        cross_source_dispersion_bps=Decimal("25"),
    )
    findings = evaluate_market_data(convention, contract, reference, now=market.observed_at)
    assert {item.code for item in findings} == {"SOURCE_CONFLICT", "REFERENCE_NOT_EXECUTABLE"}


@pytest.mark.parametrize(
    ("edge", "expected"),
    [
        ("-1", DecisionStatus.FAIL),
        ("3", DecisionStatus.WARN),
        ("7", DecisionStatus.WARN),
        ("15", DecisionStatus.PASS),
    ],
)
def test_opportunity_thresholds(contract, market, edge, expected):
    valuation = price_fx_forward(contract, market)
    valuation = replace(
        valuation,
        opportunity=replace(valuation.opportunity, executable_edge_bps=Decimal(edge)),
    )
    result = evaluate_decision(
        valuation,
        (),
        source_kind=SourceKind.BROKER,
        risk_per_trade_pct="0.5",
        worst_stress_loss_pct="1",
        reward_risk="3",
        counterparty_exposure_pct="5",
    )
    assert result.status is expected
    assert result.to_dict()["status"] == expected.value
    if expected is DecisionStatus.PASS:
        assert result.trade_ready is True
        assert result.reasons


def test_evidence_event_and_severe_findings_lower_status(contract, market):
    valuation = price_fx_forward(contract, market)
    valuation = replace(valuation, opportunity=replace(valuation.opportunity, executable_edge_bps=Decimal("15")))
    event = evaluate_decision(
        valuation,
        (),
        source_kind=SourceKind.USER,
        risk_per_trade_pct="0.5",
        worst_stress_loss_pct="1",
        reward_risk="3",
        counterparty_exposure_pct="5",
        official_event_imminent=True,
    )
    severe = evaluate_decision(
        valuation,
        (DataQualityFinding("TEST", Severity.HIGH, "high severity"),),
        source_kind=SourceKind.USER,
        risk_per_trade_pct="0.5",
        worst_stress_loss_pct="1",
        reward_risk="3",
        counterparty_exposure_pct="5",
    )
    assert event.status is DecisionStatus.WARN
    assert severe.status is DecisionStatus.FAIL


def test_model_validation_guards(convention, contract):
    with pytest.raises(ValueError, match="three-letter"):
        replace(convention, pair="US/VND", base_currency="US")
    with pytest.raises(ValueError, match="must differ"):
        replace(convention, pair="USD/USD", quote_currency="USD")
    with pytest.raises(ValueError, match="spot_lag"):
        replace(convention, spot_lag=-1)
    with pytest.raises(ValueError, match="fixing source"):
        replace(contract.ndf, fixing_source=" ")
    with pytest.raises(ValueError, match="precede"):
        replace(contract.ndf, settlement_date=contract.ndf.fixing_date - timedelta(days=1))
    with pytest.raises(ValueError, match="notional"):
        replace(contract, notional_base=0)
    with pytest.raises(ValueError, match="contract_rate"):
        replace(contract, contract_rate=0)
    with pytest.raises(ValueError, match="dates"):
        replace(contract, value_date=contract.trade_date - timedelta(days=1))
    with pytest.raises(ValueError, match="required"):
        replace(contract, ndf=None)
    with pytest.raises(ValueError, match="cannot carry"):
        replace(contract, settlement_type=SettlementType.DELIVERABLE)


def test_pricing_edge_cases_and_serialization(contract, market):
    zero_tenor = replace(contract, maturity_date=contract.value_date)
    zero_noise = replace(market, liquidity_bps=0, cross_source_dispersion_bps=0)
    result = price_fx_forward(zero_tenor, zero_noise)
    assert result.sensitivities.base_curve_pv01_quote == 0
    assert result.opportunity.edge_to_noise_ratio is None
    assert result.to_dict()["pair"] == "USD/VND"
    assert utc_now().tzinfo is not None
    assert jsonable({"direction": Direction.LONG_BASE, "values": (Decimal("1.2"),)}) == {
        "direction": "LONG_BASE",
        "values": ["1.2"],
    }

    with pytest.raises(ValueError, match="positive"):
        ndf_cash_settlement(contract, 0)
    invalid_currency = replace(contract.ndf, settlement_currency="EUR")
    with pytest.raises(ValueError, match="base or quote"):
        ndf_cash_settlement(replace(contract, ndf=invalid_currency), 25000)


def test_risk_validation_and_finite_observation_guard(contract, market):
    with pytest.raises(ValueError, match="spread_multiplier"):
        ScenarioShock("bad", spread_multiplier=0)
    with pytest.raises(ValueError, match="positive"):
        reverse_stress(contract, market, 0)
    returns = [Decimal("0")] * 249 + [Decimal("NaN")]
    result = historical_risk(contract, market, returns)
    assert result.available is False
    assert result.observations == 249
    assert len(default_scenarios()) >= 7


def test_act_360_time_fraction(convention, contract):
    act_360 = replace(convention, day_count="ACT/360")
    adjusted = replace(contract, convention=act_360)
    assert adjusted.time_to_maturity_years == Decimal((adjusted.maturity_date - adjusted.value_date).days) / Decimal("360")
