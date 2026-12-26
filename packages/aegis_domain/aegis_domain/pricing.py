from __future__ import annotations

from decimal import Decimal, localcontext

from .models import (
    BPS,
    ONE,
    ZERO,
    CostAssumptions,
    ExecutableOpportunity,
    FxContractSpec,
    MarketDataSnapshot,
    PnlAttribution,
    SensitivitySet,
    SettlementType,
    ValuationResult,
)


def _exp_decimal(value: Decimal) -> Decimal:
    with localcontext() as ctx:
        ctx.prec = 34
        return value.exp()


def _fair_forward(market: MarketDataSnapshot, years: Decimal) -> tuple[Decimal, Decimal]:
    raw = market.spot_mid * market.base_discount_factor / market.quote_discount_factor
    basis_multiplier = _exp_decimal((market.basis_bps / BPS) * years)
    adjusted = raw * basis_multiplier
    return raw, adjusted


def _pv_quote(contract: FxContractSpec, fair_forward: Decimal, market: MarketDataSnapshot) -> Decimal:
    return (
        contract.direction.sign
        * contract.notional_base
        * market.quote_discount_factor
        * (fair_forward - contract.contract_rate)
    )


def _infer_rate(discount_factor: Decimal, years: Decimal) -> Decimal:
    if years <= ZERO:
        return ZERO
    with localcontext() as ctx:
        ctx.prec = 34
        return -(discount_factor.ln()) / years


def _discount_from_rate(rate: Decimal, years: Decimal) -> Decimal:
    return _exp_decimal(-rate * years)


def _curve_pv01(
    contract: FxContractSpec,
    market: MarketDataSnapshot,
    *,
    bump_base: bool,
) -> Decimal:
    years = contract.time_to_maturity_years
    if years <= ZERO:
        return ZERO
    base_rate = _infer_rate(market.base_discount_factor, years)
    quote_rate = _infer_rate(market.quote_discount_factor, years)
    bump = Decimal("0.0001")
    base_df = _discount_from_rate(base_rate + (bump if bump_base else ZERO), years)
    quote_df = _discount_from_rate(quote_rate + (ZERO if bump_base else bump), years)
    raw = market.spot_mid * base_df / quote_df
    fair = raw * _exp_decimal((market.basis_bps / BPS) * years)
    bumped_pv = contract.direction.sign * contract.notional_base * quote_df * (fair - contract.contract_rate)
    base_pv = _pv_quote(contract, _fair_forward(market, years)[1], market)
    return bumped_pv - base_pv


def ndf_cash_settlement(contract: FxContractSpec, fixing_rate: Decimal | str | float) -> tuple[Decimal, str]:
    if contract.settlement_type is not SettlementType.NDF or contract.ndf is None:
        raise ValueError("NDF contract required")
    fixing = Decimal(str(fixing_rate))
    if fixing <= ZERO:
        raise ValueError("fixing_rate must be positive")
    signed_quote_difference = contract.direction.sign * contract.notional_base * (fixing - contract.contract_rate)
    currency = contract.ndf.settlement_currency
    if currency == contract.convention.quote_currency:
        return signed_quote_difference, currency
    if currency == contract.convention.base_currency:
        return signed_quote_difference / fixing, currency
    raise ValueError("settlement currency must be base or quote currency")


def price_fx_forward(
    contract: FxContractSpec,
    market: MarketDataSnapshot,
    costs: CostAssumptions | None = None,
) -> ValuationResult:
    costs = costs or CostAssumptions()
    years = contract.time_to_maturity_years
    raw_fair, fair = _fair_forward(market, years)
    direction_sign = contract.direction.sign
    market_entry = market.forward_ask if direction_sign > ZERO else market.forward_bid
    gross_gap_mid = direction_sign * (fair - market.forward_mid)
    spread_cost = abs(market_entry - market.forward_mid)
    fee_per_base = contract.fees_quote / contract.notional_base
    non_spread_cost_bps = costs.slippage_bps + costs.funding_bps + costs.other_cost_bps
    non_spread_cost = fair * non_spread_cost_bps / BPS + fee_per_base
    executable_edge = gross_gap_mid - spread_cost - non_spread_cost
    edge_bps = executable_edge / fair * BPS if fair else ZERO
    noise_bps = (market.liquidity_bps**2 + market.cross_source_dispersion_bps**2).sqrt()
    edge_to_noise = edge_bps / noise_bps if noise_bps > ZERO else None
    breakeven = fair - non_spread_cost if direction_sign > ZERO else fair + non_spread_cost
    band_bps = (
        market.liquidity_bps**2
        + market.cross_source_dispersion_bps**2
        + (abs(market.basis_bps) * Decimal("0.25") + Decimal("2")) ** 2
    ).sqrt()
    fair_low = fair * (ONE - band_bps / BPS)
    fair_high = fair * (ONE + band_bps / BPS)
    pv_quote = _pv_quote(contract, fair, market) - contract.fees_quote
    undiscounted_mark = direction_sign * contract.notional_base * (fair - contract.contract_rate)
    spot_move_quote = direction_sign * contract.notional_base * (market.spot_mid - contract.contract_rate)
    carry_quote = direction_sign * contract.notional_base * (raw_fair - market.spot_mid)
    basis_adjustment_quote = direction_sign * contract.notional_base * (fair - raw_fair)
    curve_discount_quote = undiscounted_mark * (market.quote_discount_factor - ONE)
    spread_slippage_quote = -contract.notional_base * (
        spread_cost + fair * costs.slippage_bps / BPS
    )
    funding_quote = -contract.notional_base * fair * costs.funding_bps / BPS
    other_costs_quote = -contract.notional_base * fair * costs.other_cost_bps / BPS
    economic_pnl = pv_quote + spread_slippage_quote + funding_quote + other_costs_quote
    settlement_currency = contract.convention.quote_currency
    pv_settlement = pv_quote
    if contract.settlement_type is SettlementType.NDF and contract.ndf is not None:
        settlement_currency = contract.ndf.settlement_currency
        if settlement_currency == contract.convention.base_currency:
            pv_settlement = pv_quote / fair
    # Differentiate discounted PV with curves and basis held fixed.
    fx_delta = direction_sign * contract.notional_base * market.quote_discount_factor * fair / market.spot_mid
    basis_bumped = fair * _exp_decimal(Decimal("0.0001") * years)
    basis_pv01 = direction_sign * contract.notional_base * market.quote_discount_factor * (basis_bumped - fair)
    pnl_attribution = PnlAttribution(
        spot_move_quote=spot_move_quote,
        carry_quote=carry_quote,
        curve_discount_quote=curve_discount_quote,
        basis_quote=basis_adjustment_quote,
        spread_slippage_quote=spread_slippage_quote,
        fees_quote=-contract.fees_quote,
        funding_quote=funding_quote,
        other_costs_quote=other_costs_quote,
        accounting_pv_quote=pv_quote,
        economic_pnl_after_costs_quote=economic_pnl,
    )
    opportunity = ExecutableOpportunity(
        direction=contract.direction,
        market_mid=market.forward_mid,
        market_entry=market_entry,
        fair_value=fair,
        gross_gap_mid=gross_gap_mid,
        spread_cost_per_base=spread_cost,
        non_spread_cost_per_base=non_spread_cost,
        executable_edge_per_base=executable_edge,
        executable_edge_bps=edge_bps,
        executable_edge_quote=executable_edge * contract.notional_base,
        breakeven_rate=breakeven,
        edge_to_noise_ratio=edge_to_noise,
    )
    sensitivities = SensitivitySet(
        fx_delta_quote_per_spot_unit=fx_delta,
        base_curve_pv01_quote=_curve_pv01(contract, market, bump_base=True),
        quote_curve_pv01_quote=_curve_pv01(contract, market, bump_base=False),
        basis_pv01_quote=basis_pv01,
    )
    trace = (
        f"S_mid = ({market.spot_bid} + {market.spot_ask}) / 2 = {market.spot_mid}",
        "F_raw = S_mid × DF_base / DF_quote",
        f"F_raw = {market.spot_mid} × {market.base_discount_factor} / {market.quote_discount_factor} = {raw_fair}",
        f"F_adjusted = F_raw × exp(basis_bps × T / 10,000) = {fair}",
        f"Executable edge = directional fair-mid gap − half spread − non-spread costs = {executable_edge}",
    )
    assumptions = (
        "BASE/QUOTE nghĩa là số đơn vị quote currency cho một đơn vị base currency.",
        "Discount factors và market quotes cùng valuation timestamp hoặc đã được kiểm soát độ lệch.",
        "Executable entry dùng ask cho LONG_BASE và bid cho SHORT_BASE.",
        "Fair-value range là uncertainty band, không phải xác suất bảo đảm.",
    )
    return ValuationResult(
        pair=contract.convention.pair,
        settlement_type=contract.settlement_type,
        fair_forward=fair,
        fair_value_low=fair_low,
        fair_value_high=fair_high,
        forward_points=fair - market.spot_mid,
        present_value_quote=pv_quote,
        present_value_settlement=pv_settlement,
        settlement_currency=settlement_currency,
        opportunity=opportunity,
        sensitivities=sensitivities,
        pnl_attribution=pnl_attribution,
        carry_quote=carry_quote,
        basis_adjustment_quote=basis_adjustment_quote,
        fee_quote=contract.fees_quote,
        calculation_trace=trace,
        assumptions=assumptions,
        model_version=market.model_version,
    )
