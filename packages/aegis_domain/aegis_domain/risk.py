from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Iterable, Sequence

import numpy as np

from .models import BPS, ZERO, CostAssumptions, FxContractSpec, MarketDataSnapshot, decimal, jsonable
from .pricing import price_fx_forward


@dataclass(frozen=True, slots=True)
class ScenarioShock:
    name: str
    spot_pct: Decimal = ZERO
    base_rate_bps: Decimal = ZERO
    quote_rate_bps: Decimal = ZERO
    basis_bps: Decimal = ZERO
    spread_multiplier: Decimal = Decimal("1")
    slippage_bps: Decimal = ZERO

    def __post_init__(self) -> None:
        for name in ("spot_pct", "base_rate_bps", "quote_rate_bps", "basis_bps", "spread_multiplier", "slippage_bps"):
            object.__setattr__(self, name, decimal(getattr(self, name)))
        if self.spread_multiplier <= ZERO:
            raise ValueError("spread_multiplier must be positive")


@dataclass(frozen=True, slots=True)
class ScenarioResult:
    name: str
    fair_forward: Decimal
    present_value_quote: Decimal
    market_pnl_change_quote: Decimal
    liquidity_cost_quote: Decimal
    pnl_change_quote: Decimal
    spot: Decimal
    forward_bid: Decimal
    forward_ask: Decimal
    shocks: dict[str, str]

    def to_dict(self) -> dict:
        return jsonable(self)


@dataclass(frozen=True, slots=True)
class HistoricalRiskResult:
    available: bool
    observations: int
    confidence_es: Decimal
    confidence_var: Decimal
    var_quote: Decimal | None
    expected_shortfall_quote: Decimal | None
    worst_loss_quote: Decimal | None
    message: str

    def to_dict(self) -> dict:
        return jsonable(self)


def _bump_discount_factor(discount_factor: Decimal, years: Decimal, rate_bps: Decimal) -> Decimal:
    if years <= ZERO or rate_bps == ZERO:
        return discount_factor
    rate = -Decimal(str(np.log(float(discount_factor)))) / years
    bumped = rate + rate_bps / BPS
    return Decimal(str(np.exp(float(-bumped * years))))


def _scenario_market(contract: FxContractSpec, market: MarketDataSnapshot, shock: ScenarioShock) -> MarketDataSnapshot:
    years = contract.time_to_maturity_years
    spot_mid = market.spot_mid * (Decimal("1") + shock.spot_pct)
    spot_half_spread = (market.spot_ask - market.spot_bid) / Decimal("2") * shock.spread_multiplier
    forward_mid = market.forward_mid * (Decimal("1") + shock.spot_pct)
    forward_half_spread = (market.forward_ask - market.forward_bid) / Decimal("2") * shock.spread_multiplier
    return replace(
        market,
        spot_bid=spot_mid - spot_half_spread,
        spot_ask=spot_mid + spot_half_spread,
        forward_bid=forward_mid - forward_half_spread,
        forward_ask=forward_mid + forward_half_spread,
        base_discount_factor=_bump_discount_factor(market.base_discount_factor, years, shock.base_rate_bps),
        quote_discount_factor=_bump_discount_factor(market.quote_discount_factor, years, shock.quote_rate_bps),
        basis_bps=market.basis_bps + shock.basis_bps,
        liquidity_bps=market.liquidity_bps * shock.spread_multiplier + shock.slippage_bps,
    )


def run_scenarios(
    contract: FxContractSpec,
    market: MarketDataSnapshot,
    shocks: Iterable[ScenarioShock],
) -> tuple[ScenarioResult, ...]:
    base = price_fx_forward(contract, market)
    results: list[ScenarioResult] = []
    for shock in shocks:
        stressed_market = _scenario_market(contract, market, shock)
        stressed = price_fx_forward(contract, stressed_market, CostAssumptions(slippage_bps=shock.slippage_bps))
        market_pnl_change = stressed.present_value_quote - base.present_value_quote
        base_half_spread = (market.forward_ask - market.forward_bid) / Decimal("2")
        stressed_half_spread = (stressed_market.forward_ask - stressed_market.forward_bid) / Decimal("2")
        incremental_spread = max(ZERO, stressed_half_spread - base_half_spread)
        incremental_slippage = stressed.fair_forward * shock.slippage_bps / BPS
        liquidity_cost = contract.notional_base * (incremental_spread + incremental_slippage)
        results.append(
            ScenarioResult(
                name=shock.name,
                fair_forward=stressed.fair_forward,
                present_value_quote=stressed.present_value_quote,
                market_pnl_change_quote=market_pnl_change,
                liquidity_cost_quote=liquidity_cost,
                pnl_change_quote=market_pnl_change - liquidity_cost,
                spot=stressed_market.spot_mid,
                forward_bid=stressed_market.forward_bid,
                forward_ask=stressed_market.forward_ask,
                shocks={
                    "spot_pct": str(shock.spot_pct),
                    "base_rate_bps": str(shock.base_rate_bps),
                    "quote_rate_bps": str(shock.quote_rate_bps),
                    "basis_bps": str(shock.basis_bps),
                    "spread_multiplier": str(shock.spread_multiplier),
                    "slippage_bps": str(shock.slippage_bps),
                },
            )
        )
    return tuple(results)


def _spot_return_exposure_quote(contract: FxContractSpec, market: MarketDataSnapshot) -> Decimal:
    """Signed quote-PV change per unit fractional spot return, curves/basis fixed."""
    delta = price_fx_forward(contract, market).sensitivities.fx_delta_quote_per_spot_unit
    return delta * market.spot_mid


def historical_risk(
    contract: FxContractSpec,
    market: MarketDataSnapshot,
    spot_returns: Sequence[Decimal | float | str],
    *,
    min_observations: int = 250,
    es_confidence: Decimal = Decimal("0.975"),
    var_confidence: Decimal = Decimal("0.99"),
) -> HistoricalRiskResult:
    observations = len(spot_returns)
    if observations < min_observations:
        return HistoricalRiskResult(
            available=False,
            observations=observations,
            confidence_es=es_confidence,
            confidence_var=var_confidence,
            var_quote=None,
            expected_shortfall_quote=None,
            worst_loss_quote=None,
            message=f"Cần tối thiểu {min_observations} quan sát hợp lệ; hiện có {observations}.",
        )
    returns = np.asarray([float(decimal(item)) for item in spot_returns], dtype=np.float64)
    returns = returns[np.isfinite(returns)]
    if returns.size < min_observations:
        return HistoricalRiskResult(
            available=False,
            observations=int(returns.size),
            confidence_es=es_confidence,
            confidence_var=var_confidence,
            var_quote=None,
            expected_shortfall_quote=None,
            worst_loss_quote=None,
            message="Số quan sát hữu hạn sau validation không đủ.",
        )
    exposure = float(_spot_return_exposure_quote(contract, market))
    pnl = exposure * returns
    losses = -pnl
    var_value = max(0.0, float(np.quantile(losses, float(var_confidence), method="linear")))
    es_cutoff = float(np.quantile(losses, float(es_confidence), method="linear"))
    tail = losses[losses >= es_cutoff]
    es_value = max(0.0, float(np.mean(tail))) if tail.size else var_value
    return HistoricalRiskResult(
        available=True,
        observations=int(returns.size),
        confidence_es=es_confidence,
        confidence_var=var_confidence,
        var_quote=Decimal(str(var_value)),
        expected_shortfall_quote=Decimal(str(es_value)),
        worst_loss_quote=Decimal(str(max(0.0, float(np.max(losses))))),
        message="Historical risk dùng empirical spot shocks; không giả định diversification benefit.",
    )


def reverse_stress(
    contract: FxContractSpec,
    market: MarketDataSnapshot,
    loss_limit_quote: Decimal | str | float,
) -> dict[str, str]:
    limit_value = decimal(loss_limit_quote)
    if limit_value <= ZERO:
        raise ValueError("loss_limit_quote must be positive")
    exposure = _spot_return_exposure_quote(contract, market)
    signed_shock = -limit_value / exposure
    adverse_direction = "SPOT_DOWN" if signed_shock < ZERO else "SPOT_UP"
    return {
        "loss_limit_quote": str(limit_value),
        "required_spot_shock_pct": str(signed_shock * Decimal("100")),
        "adverse_direction": adverse_direction,
        "assumption": "Linear FX delta; liquidity, basis và curve shocks được giữ nguyên.",
    }


def default_scenarios() -> tuple[ScenarioShock, ...]:
    return (
        ScenarioShock("Spot -5%", spot_pct=Decimal("-0.05")),
        ScenarioShock("Spot -2%", spot_pct=Decimal("-0.02")),
        ScenarioShock("Base", spot_pct=ZERO),
        ScenarioShock("Spot +2%", spot_pct=Decimal("0.02")),
        ScenarioShock("Spot +5%", spot_pct=Decimal("0.05")),
        ScenarioShock("Liquidity stress", spread_multiplier=Decimal("2"), slippage_bps=Decimal("15")),
        ScenarioShock("Combined adverse", spot_pct=Decimal("-0.05"), base_rate_bps=Decimal("100"), quote_rate_bps=Decimal("-100"), basis_bps=Decimal("-50"), spread_multiplier=Decimal("2"), slippage_bps=Decimal("20")),
    )
