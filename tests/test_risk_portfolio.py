from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from aegis_domain.models import Direction, SettlementType
from aegis_domain.portfolio import PositionExposure, aggregate_portfolio
from aegis_domain.risk import ScenarioShock, historical_risk, reverse_stress, run_scenarios


def test_historical_risk_unavailable_below_threshold(contract, market):
    result = historical_risk(contract, market, [Decimal("0.01")] * 249)
    assert result.available is False
    assert result.var_quote is None


def test_historical_risk_available(contract, market):
    returns = [Decimal(str(((index % 17) - 8) / 1000)) for index in range(520)]
    result = historical_risk(contract, market, returns)
    assert result.available is True
    assert result.observations == 520
    assert result.expected_shortfall_quote is not None
    assert result.expected_shortfall_quote >= Decimal("0")


def test_reverse_stress_direction(contract, market):
    long_result = reverse_stress(contract, market, Decimal("50000000"))
    short_result = reverse_stress(replace(contract, direction=Direction.SHORT_BASE), market, Decimal("50000000"))
    assert long_result["adverse_direction"] == "SPOT_DOWN"
    assert short_result["adverse_direction"] == "SPOT_UP"


def test_scenario_spot_down_hurts_long(contract, market):
    scenarios = run_scenarios(contract, market, [ScenarioShock("down", spot_pct=Decimal("-0.05"))])
    assert scenarios[0].pnl_change_quote < Decimal("0")


def test_liquidity_stress_has_incremental_economic_loss(contract, market):
    result = run_scenarios(
        contract,
        market,
        [ScenarioShock("liquidity", spread_multiplier=Decimal("2"), slippage_bps=Decimal("15"))],
    )[0]
    assert result.market_pnl_change_quote == Decimal("0")
    assert result.liquidity_cost_quote > Decimal("0")
    assert result.pnl_change_quote == -result.liquidity_cost_quote


def test_portfolio_has_no_unvalidated_diversification():
    positions = [
        PositionExposure("USD/VND", "USD", "VND", Direction.LONG_BASE, Decimal("100000"), Decimal("25000"), "A", "3M", SettlementType.NDF, Decimal("10000000")),
        PositionExposure("EUR/USD", "EUR", "USD", Direction.SHORT_BASE, Decimal("50000"), Decimal("1.1"), "B", "6M", SettlementType.DELIVERABLE, Decimal("5000")),
    ]
    result = aggregate_portfolio(positions)
    assert result["diversification_credit_applied"] is False
    assert result["positions"] == 2
    assert Decimal(result["conservative_worst_stress_loss"]) == Decimal("10005000")
