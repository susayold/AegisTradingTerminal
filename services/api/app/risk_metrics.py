from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Iterable


ZERO = Decimal("0")
ONE_HUNDRED = Decimal("100")

CATEGORY_LABELS = {
    "EXECUTIVE": "Executive risk",
    "OPPORTUNITY": "Opportunity & execution",
    "MARKET_RISK": "Market risk",
    "TAIL_RISK": "Tail risk & stress",
    "LIQUIDITY": "Liquidity & funding",
    "PORTFOLIO": "Portfolio & concentration",
    "LIMITS": "Limits & capital",
    "DATA_QUALITY": "Data quality",
    "MODEL_RISK": "Model risk",
    "SETTLEMENT": "Settlement & operations",
    "DECISION": "Decision quality",
}


def _decimal(value: Any, default: Decimal = ZERO) -> Decimal:
    if value is None:
        return default
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _divide(numerator: Decimal, denominator: Decimal) -> Decimal:
    return numerator / denominator if denominator else ZERO


def _high_bad(value: Decimal | None, warn: Decimal, fail: Decimal) -> str:
    if value is None:
        return "UNAVAILABLE"
    if value >= fail:
        return "FAIL"
    if value >= warn:
        return "WARN"
    return "PASS"


def _low_bad(value: Decimal | None, warn: Decimal, fail: Decimal) -> str:
    if value is None:
        return "UNAVAILABLE"
    if value < fail:
        return "FAIL"
    if value < warn:
        return "WARN"
    return "PASS"


def _low_bad_inclusive(value: Decimal | None, warn: Decimal, fail: Decimal) -> str:
    if value is None:
        return "UNAVAILABLE"
    if value <= fail:
        return "FAIL"
    if value <= warn:
        return "WARN"
    return "PASS"


def _context_status(value: Decimal | None) -> str:
    return "UNAVAILABLE" if value is None else "PASS"


def _metric(
    metric_id: str,
    label: str,
    category: str,
    value: Decimal | int | None,
    unit: str,
    status: str,
    *,
    formula: str,
    description: str,
    source: str,
    target: str = "Context only",
    warning_threshold: str = "N/A",
    fail_threshold: str = "N/A",
    priority: str = "DIAGNOSTIC",
    polarity: str = "CONTEXT",
    trend_delta: Decimal | None = None,
    scope: str = "Selected instrument",
) -> dict[str, Any]:
    return {
        "id": metric_id,
        "label": label,
        "category": category,
        "category_label": CATEGORY_LABELS[category],
        "value": value,
        "unit": unit,
        "status": status,
        "available": value is not None,
        "formula": formula,
        "description": description,
        "source": source,
        "target": target,
        "warning_threshold": warning_threshold,
        "fail_threshold": fail_threshold,
        "priority": priority,
        "polarity": polarity,
        "trend_delta": trend_delta,
        "scope": scope,
    }


def _quote_to_usd(currency: str, calculations: Iterable[Any]) -> Decimal | None:
    currency = currency.upper()
    if currency == "USD":
        return Decimal("1")
    for calc in calculations:
        convention = calc.convention
        spot = calc.market.spot_mid
        if convention.base_currency == "USD" and convention.quote_currency == currency and spot:
            return ONE_HUNDRED / (spot * ONE_HUNDRED)
        if convention.base_currency == currency and convention.quote_currency == "USD":
            return spot
    return None


def _position_value_usd(calc: Any, calculations: Iterable[Any]) -> Decimal | None:
    base = calc.convention.base_currency
    if base == "USD":
        return calc.contract.notional_base
    if calc.convention.quote_currency == "USD":
        return calc.contract.notional_base * calc.market.spot_mid
    conversion = _quote_to_usd(calc.convention.quote_currency, calculations)
    if conversion is None:
        return None
    return calc.contract.notional_base * calc.market.spot_mid * conversion


def _concentration_rows(calculations: list[Any]) -> tuple[list[dict[str, Any]], dict[str, Decimal]]:
    dimensions: dict[str, dict[str, Decimal]] = {
        "Counterparty": defaultdict(Decimal),
        "Base currency": defaultdict(Decimal),
        "Tenor": defaultdict(Decimal),
        "Settlement": defaultdict(Decimal),
        "Venue": defaultdict(Decimal),
    }
    total = ZERO
    for calc in calculations:
        value = _position_value_usd(calc, calculations) or ZERO
        total += value
        dimensions["Counterparty"][calc.contract.counterparty] += value
        dimensions["Base currency"][calc.convention.base_currency] += value
        dimensions["Tenor"][calc.market.tenor] += value
        dimensions["Settlement"][calc.contract.settlement_type.value] += value
        dimensions["Venue"][calc.contract.venue] += value
    rows: list[dict[str, Any]] = []
    maxima: dict[str, Decimal] = {}
    for dimension, values in dimensions.items():
        maxima[dimension] = ZERO
        for name, value in sorted(values.items(), key=lambda item: item[1], reverse=True):
            share = _divide(value, total) * ONE_HUNDRED
            maxima[dimension] = max(maxima[dimension], share)
            rows.append(
                {
                    "dimension": dimension,
                    "name": name,
                    "exposure_usd": value,
                    "share_pct": share,
                    "status": _high_bad(share, Decimal("35"), Decimal("50")),
                }
            )
    return rows, maxima


def build_risk_intelligence(
    selected: Any,
    calculations: list[Any],
    *,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    as_of = (as_of or datetime.now(timezone.utc)).astimezone(timezone.utc)
    valuation = selected.valuation
    opportunity = valuation.opportunity
    attribution = valuation.pnl_attribution
    contract = selected.contract
    market = selected.market
    equity = contract.account_equity_quote or Decimal("1")
    notional_quote = contract.notional_base * market.spot_mid
    scenarios = list(selected.scenarios)
    worst_scenario = min(scenarios, key=lambda item: item.pnl_change_quote)
    best_scenario = max(scenarios, key=lambda item: item.pnl_change_quote)
    loss_scenarios = [item for item in scenarios if item.pnl_change_quote < ZERO]
    worst_loss = max(ZERO, -worst_scenario.pnl_change_quote)
    worst_stress_pct = _divide(worst_loss, equity) * ONE_HUNDRED
    historical = selected.historical
    var_quote = historical.var_quote if historical.available else None
    es_quote = historical.expected_shortfall_quote if historical.available else None
    var_pct = _divide(var_quote, equity) * ONE_HUNDRED if var_quote is not None else None
    es_pct = _divide(es_quote, equity) * ONE_HUNDRED if es_quote is not None else None
    es_var_ratio = _divide(es_quote, var_quote) if es_quote is not None and var_quote else None
    reverse_pct = _divide(equity * Decimal("0.03"), notional_quote) * ONE_HUNDRED
    spread_bps = _divide(market.forward_ask - market.forward_bid, market.forward_mid) * Decimal("10000")
    spot_spread_bps = _divide(market.spot_ask - market.spot_bid, market.spot_mid) * Decimal("10000")
    gross_gap_bps = _divide(opportunity.gross_gap_mid, valuation.fair_forward) * Decimal("10000")
    spread_cost_bps = _divide(opportunity.spread_cost_per_base, valuation.fair_forward) * Decimal("10000")
    non_spread_cost_bps = _divide(opportunity.non_spread_cost_per_base, valuation.fair_forward) * Decimal("10000")
    all_in_cost_bps = spread_cost_bps + non_spread_cost_bps
    cost_consumption_pct = _divide(all_in_cost_bps, abs(gross_gap_bps)) * ONE_HUNDRED if gross_gap_bps else None
    fair_band_width_bps = _divide(valuation.fair_value_high - valuation.fair_value_low, valuation.fair_forward) * Decimal("10000")
    breakeven_distance_bps = _divide(abs(opportunity.breakeven_rate - opportunity.market_entry), valuation.fair_forward) * Decimal("10000")
    pv_equity_pct = _divide(valuation.present_value_quote, equity) * ONE_HUNDRED
    pv01_total = abs(valuation.sensitivities.base_curve_pv01_quote) + abs(valuation.sensitivities.quote_curve_pv01_quote) + abs(valuation.sensitivities.basis_pv01_quote)
    pv01_equity_bp = _divide(pv01_total, equity) * Decimal("10000")
    liquidity_scenario = next((item for item in scenarios if "Liquidity" in item.name), None)
    combined_scenario = next((item for item in scenarios if "Combined" in item.name), worst_scenario)
    quote_age_min = Decimal(str(max(0, (as_of - market.observed_at).total_seconds() / 60)))
    expiry_headroom_min = Decimal(str((market.expires_at - as_of).total_seconds() / 60))
    findings = tuple(selected.findings)
    severity_counts = {severity: sum(1 for finding in findings if finding.severity.value == severity) for severity in ("CRITICAL", "HIGH", "MEDIUM", "LOW")}
    data_quality_score = max(
        ZERO,
        Decimal("100")
        - Decimal(severity_counts["CRITICAL"] * 35)
        - Decimal(severity_counts["HIGH"] * 20)
        - Decimal(severity_counts["MEDIUM"] * 5)
        - Decimal(severity_counts["LOW"] * 2),
    )
    convention_coverage = _divide(Decimal(sum(1 for item in calculations if item.convention.validated)), Decimal(len(calculations))) * ONE_HUNDRED
    curve_coverage = _divide(
        Decimal(sum(1 for item in calculations if item.convention.base_curve_id and item.convention.quote_curve_id)),
        Decimal(len(calculations)),
    ) * ONE_HUNDRED
    executable_source_coverage = _divide(
        Decimal(sum(1 for item in calculations if item.market.source_kind.value in {"BROKER", "USER"})),
        Decimal(len(calculations)),
    ) * ONE_HUNDRED
    synthetic_share = _divide(
        Decimal(sum(1 for item in calculations if item.market.source_kind.value == "SYNTHETIC")),
        Decimal(len(calculations)),
    ) * ONE_HUNDRED
    concentration_rows, concentration_max = _concentration_rows(calculations)
    gross_exposure_usd = sum((_position_value_usd(item, calculations) or ZERO for item in calculations), ZERO)
    selected_equity_usd = equity * (_quote_to_usd(selected.convention.quote_currency, calculations) or ZERO)
    stress_loss_usd = ZERO
    net_directional_usd = ZERO
    portfolio_rows: list[dict[str, Any]] = []
    for calc in calculations:
        value_usd = _position_value_usd(calc, calculations) or ZERO
        quote_conversion = _quote_to_usd(calc.convention.quote_currency, calculations) or ZERO
        position_worst = max(ZERO, max((-item.pnl_change_quote for item in calc.scenarios), default=ZERO))
        position_stress_usd = position_worst * quote_conversion
        stress_loss_usd += position_stress_usd
        net_directional_usd += calc.contract.direction.sign * value_usd
        position_pv_usd = calc.valuation.present_value_quote * quote_conversion
        delta_1pct_usd = calc.valuation.sensitivities.fx_delta_quote_per_spot_unit * calc.market.spot_mid * Decimal("0.01") * quote_conversion
        portfolio_rows.append(
            {
                "pair": calc.convention.pair,
                "direction": calc.contract.direction.value,
                "tenor": calc.market.tenor,
                "settlement_type": calc.contract.settlement_type.value,
                "counterparty": calc.contract.counterparty,
                "venue": calc.contract.venue,
                "market_value_usd": value_usd,
                "pv_usd": position_pv_usd,
                "delta_1pct_usd": delta_1pct_usd,
                "stress_loss_usd": position_stress_usd,
                "stress_share_pct": ZERO,
                "status": calc.decision.risk_status.value,
            }
        )
    for row in portfolio_rows:
        row["stress_share_pct"] = _divide(row["stress_loss_usd"], stress_loss_usd) * ONE_HUNDRED
    gross_leverage = _divide(gross_exposure_usd, selected_equity_usd) if selected_equity_usd else None
    stress_capital_pct = _divide(stress_loss_usd, selected_equity_usd) * ONE_HUNDRED if selected_equity_usd else None
    counterparty_hhi = sum((row["share_pct"] / ONE_HUNDRED) ** 2 for row in concentration_rows if row["dimension"] == "Counterparty") * Decimal("10000")
    currency_hhi = sum((row["share_pct"] / ONE_HUNDRED) ** 2 for row in concentration_rows if row["dimension"] == "Base currency") * Decimal("10000")
    ndf_share = next((row["share_pct"] for row in concentration_rows if row["dimension"] == "Settlement" and row["name"] == "NDF"), ZERO)
    fail_limit_count = sum(1 for check in selected.decision.limit_checks.values() if not bool(check["passed"]))
    limit_pass_rate = _divide(Decimal(len(selected.decision.limit_checks) - fail_limit_count), Decimal(len(selected.decision.limit_checks))) * ONE_HUNDRED
    stress_limit_util = _divide(worst_stress_pct, Decimal("3")) * ONE_HUNDRED
    risk_trade_util = _divide(_decimal(selected.decision.limit_checks["risk_per_trade_pct"]["value"]), Decimal("1")) * ONE_HUNDRED
    counterparty_util = _divide(concentration_max.get("Counterparty", ZERO), Decimal("40")) * ONE_HUNDRED
    reward_risk = _decimal(selected.decision.limit_checks["reward_risk"]["value"])
    reward_risk_headroom = reward_risk - Decimal("2")
    min_limit_headroom = min(ONE_HUNDRED - risk_trade_util, ONE_HUNDRED - stress_limit_util, ONE_HUNDRED - counterparty_util)
    collateral_ratio = _divide(contract.collateral_quote, notional_quote) * ONE_HUNDRED
    uncovered_notional = max(ZERO, notional_quote - contract.collateral_quote)
    settlement_complete = Decimal("100") if contract.settlement_type.value == "DELIVERABLE" or contract.ndf is not None else ZERO
    history_coverage = _divide(Decimal(historical.observations), Decimal("500")) * ONE_HUNDRED
    source_agreement_score = max(ZERO, Decimal("100") - market.cross_source_dispersion_bps)
    fixing_days = Decimal((contract.ndf.fixing_date - as_of.date()).days) if contract.ndf else None

    metrics: list[dict[str, Any]] = []

    def add(*args, **kwargs) -> None:
        metrics.append(_metric(*args, **kwargs))

    # Executive risk - the default operating view.
    add("active_risk_cases", "Active risk cases", "EXECUTIVE", None, "count", "UNAVAILABLE", formula="Count of ACTIVE cases", description="Populated after the case catalog is evaluated.", source="Aegis rule engine", priority="HERO")
    add("worst_stress_pct", "Worst stress / equity", "EXECUTIVE", worst_stress_pct, "%", _high_bad(worst_stress_pct, Decimal("2"), Decimal("3")), formula="max(0,-min scenario P&L) / account equity", description="Largest deterministic/combined loss relative to selected account equity.", source="Scenario full revaluation", target="< 2%", warning_threshold=">= 2%", fail_threshold=">= 3%", priority="HERO", polarity="HIGH_BAD")
    add("expected_shortfall_pct", "Expected Shortfall / equity", "EXECUTIVE", es_pct, "%", _high_bad(es_pct, Decimal("2"), Decimal("3")), formula="Historical ES 97.5% / account equity", description="Average tail loss beyond the empirical 97.5% cutoff.", source="Validated historical returns", target="< 2%", warning_threshold=">= 2%", fail_threshold=">= 3%", priority="HERO", polarity="HIGH_BAD")
    add("reverse_stress_buffer", "Reverse-stress breakpoint", "EXECUTIVE", abs(reverse_pct), "% spot", _low_bad_inclusive(abs(reverse_pct), Decimal("3"), Decimal("2")), formula="3% equity loss limit / spot exposure", description="Smallest linear adverse spot move that consumes the stress loss limit.", source="FX delta reverse stress", target="> 3%", warning_threshold="<= 3%", fail_threshold="<= 2%", priority="HERO", polarity="LOW_BAD")
    add("portfolio_gross_usd", "Gross portfolio exposure", "EXECUTIVE", gross_exposure_usd, "USD", _context_status(gross_exposure_usd), formula="Sum absolute position market value converted to USD", description="Gross size before any netting or diversification benefit.", source="Sample portfolio + FX conversions", priority="HERO", scope="Portfolio")
    add("min_limit_headroom", "Minimum limit headroom", "EXECUTIVE", min_limit_headroom, "%", _low_bad_inclusive(min_limit_headroom, Decimal("20"), ZERO), formula="min(100 - utilization) across core limits", description="Smallest remaining buffer across trade, stress and concentration limits.", source="Risk limit engine", target="> 20%", warning_threshold="<= 20%", fail_threshold="<= 0%", priority="HERO", polarity="LOW_BAD")
    add("data_quality_score", "Evidence quality score", "EXECUTIVE", data_quality_score, "/100", _low_bad(data_quality_score, Decimal("90"), Decimal("70")), formula="100 - weighted quality findings", description="Transparent diagnostic score; it does not alter pricing or replace PASS/WARN/FAIL.", source="Data-quality findings", target=">= 90", warning_threshold="< 90", fail_threshold="< 70", priority="HERO", polarity="LOW_BAD")
    add("executable_edge", "Executable edge", "EXECUTIVE", opportunity.executable_edge_bps, "bps", "FAIL" if opportunity.executable_edge_bps <= ZERO else _low_bad(opportunity.executable_edge_bps, Decimal("10"), ZERO), formula="Directional FV gap - spread - slippage - funding - fees", description="Opportunity remaining after executable costs.", source="Pricing engine", target=">= 10 bps", warning_threshold="< 10 bps", fail_threshold="<= 0 bps", priority="HERO", polarity="LOW_BAD")

    # Opportunity and execution economics.
    add("gross_gap_bps", "Gross fair-value gap", "OPPORTUNITY", gross_gap_bps, "bps", _context_status(gross_gap_bps), formula="direction * (fair - market mid) / fair", description="Pre-cost model dislocation against market mid.", source="Pricing engine")
    add("edge_quote", "Executable edge amount", "OPPORTUNITY", opportunity.executable_edge_quote, contract.convention.quote_currency, "FAIL" if opportunity.executable_edge_bps <= ZERO else _low_bad(opportunity.executable_edge_bps, Decimal("10"), ZERO), formula="edge per base * base notional", description="Estimated quote-currency opportunity after costs.", source="Pricing engine")
    add("edge_to_noise", "Edge-to-noise ratio", "OPPORTUNITY", opportunity.edge_to_noise_ratio, "x", _low_bad_inclusive(opportunity.edge_to_noise_ratio, Decimal("2"), Decimal("1")), formula="executable edge bps / sqrt(liquidity² + dispersion²)", description="Edge strength relative to observable noise proxies.", source="Pricing + data quality", target="> 2x", warning_threshold="<= 2x", fail_threshold="<= 1x", polarity="LOW_BAD")
    add("all_in_cost_bps", "All-in execution cost", "OPPORTUNITY", all_in_cost_bps, "bps", _high_bad(all_in_cost_bps, Decimal("12"), Decimal("20")), formula="half spread + slippage + funding + other + allocated fee", description="Total modeled cost consumed before opportunity becomes executable.", source="Pricing assumptions", target="< 12 bps", warning_threshold=">= 12 bps", fail_threshold=">= 20 bps", polarity="HIGH_BAD")
    add("cost_consumption", "Cost consumption of gross gap", "OPPORTUNITY", cost_consumption_pct, "%", _high_bad(cost_consumption_pct, Decimal("50"), Decimal("100")), formula="all-in cost bps / abs(gross gap bps)", description="Share of gross model gap lost to execution and carry costs.", source="Pricing engine", target="< 50%", warning_threshold=">= 50%", fail_threshold=">= 100%", polarity="HIGH_BAD")
    add("breakeven_distance", "Breakeven distance", "OPPORTUNITY", breakeven_distance_bps, "bps", _low_bad_inclusive(breakeven_distance_bps, Decimal("8"), ZERO), formula="abs(breakeven - entry) / fair", description="Rate cushion between executable entry and breakeven.", source="Pricing engine", target="> 8 bps", warning_threshold="<= 8 bps", fail_threshold="<= 0 bps", polarity="LOW_BAD")
    add("fair_band_width", "Fair-value uncertainty width", "OPPORTUNITY", fair_band_width_bps, "bps", _high_bad(fair_band_width_bps, Decimal("20"), Decimal("40")), formula="(FV high - FV low) / FV", description="Uncertainty from liquidity, basis and source dispersion.", source="Pricing uncertainty model", target="< 20 bps", warning_threshold=">= 20 bps", fail_threshold=">= 40 bps", polarity="HIGH_BAD")
    add("reward_risk", "Reward / risk", "OPPORTUNITY", reward_risk, "x", _low_bad(reward_risk, Decimal("2.4"), Decimal("2")), formula="planned reward distance / planned stop distance", description="Payoff asymmetry from the configured setup.", source="Decision policy", target=">= 2.4x", warning_threshold="< 2.4x", fail_threshold="< 2x", polarity="LOW_BAD")
    add("carry_bps", "Carry contribution", "OPPORTUNITY", _divide(valuation.carry_quote, contract.notional_base * valuation.fair_forward) * Decimal("10000"), "bps", _context_status(valuation.carry_quote), formula="carry quote / (notional * fair)", description="Rate differential contribution separated from spot and basis.", source="P&L attribution")
    add("basis_adjustment_bps", "Basis adjustment", "OPPORTUNITY", _divide(valuation.basis_adjustment_quote, contract.notional_base * valuation.fair_forward) * Decimal("10000"), "bps", _high_bad(abs(_divide(valuation.basis_adjustment_quote, contract.notional_base * valuation.fair_forward) * Decimal("10000")), Decimal("10"), Decimal("25")), formula="basis attribution / fair notional", description="Cross-currency basis adjustment embedded in fair value.", source="P&L attribution", polarity="HIGH_BAD")
    add("accounting_pv", "Accounting model PV", "OPPORTUNITY", attribution.accounting_pv_quote, contract.convention.quote_currency, _context_status(attribution.accounting_pv_quote), formula="spot + carry + curve + basis + fees", description="Discounted model mark before incremental execution costs.", source="P&L attribution")
    add("economic_pnl", "Economic P&L after costs", "OPPORTUNITY", attribution.economic_pnl_after_costs_quote, contract.convention.quote_currency, _context_status(attribution.economic_pnl_after_costs_quote), formula="accounting PV - spread/slippage - funding - other costs", description="Decision economics after modeled transaction costs.", source="P&L attribution")

    # Market, curve and basis risk.
    add("pv_equity_pct", "MTM / equity", "MARKET_RISK", pv_equity_pct, "%", _high_bad(abs(pv_equity_pct), Decimal("2"), Decimal("5")), formula="PV / account equity", description="Current model mark relative to available capital.", source="Pricing engine", target="abs < 2%", warning_threshold="abs >= 2%", fail_threshold="abs >= 5%", polarity="HIGH_BAD")
    add("fx_delta", "FX delta", "MARKET_RISK", valuation.sensitivities.fx_delta_quote_per_spot_unit, f"{contract.convention.quote_currency}/spot", _context_status(valuation.sensitivities.fx_delta_quote_per_spot_unit), formula="direction * notional * DF base", description="First-order PV change per one spot-rate unit.", source="Sensitivity engine")
    add("fx_delta_1pct", "FX delta for 1% spot move", "MARKET_RISK", valuation.sensitivities.fx_delta_quote_per_spot_unit * market.spot_mid * Decimal("0.01"), contract.convention.quote_currency, _high_bad(abs(valuation.sensitivities.fx_delta_quote_per_spot_unit * market.spot_mid * Decimal("0.01")) / equity * ONE_HUNDRED, Decimal("1"), Decimal("2")), formula="FX delta * spot * 1%", description="Linear loss/gain magnitude for a one-percent spot move.", source="Sensitivity engine", polarity="HIGH_BAD")
    add("base_curve_pv01", "Base curve PV01", "MARKET_RISK", valuation.sensitivities.base_curve_pv01_quote, contract.convention.quote_currency, _context_status(valuation.sensitivities.base_curve_pv01_quote), formula="PV(base curve +1bp) - base PV", description="Exposure to a one-basis-point base curve shock.", source="Sensitivity engine")
    add("quote_curve_pv01", "Quote curve PV01", "MARKET_RISK", valuation.sensitivities.quote_curve_pv01_quote, contract.convention.quote_currency, _context_status(valuation.sensitivities.quote_curve_pv01_quote), formula="PV(quote curve +1bp) - base PV", description="Exposure to a one-basis-point quote curve shock.", source="Sensitivity engine")
    add("net_curve_pv01", "Net curve PV01", "MARKET_RISK", valuation.sensitivities.base_curve_pv01_quote + valuation.sensitivities.quote_curve_pv01_quote, contract.convention.quote_currency, _context_status(pv01_total), formula="base PV01 + quote PV01", description="Net first-order curve risk after natural offset.", source="Sensitivity engine")
    add("basis_pv01", "Basis PV01", "MARKET_RISK", valuation.sensitivities.basis_pv01_quote, contract.convention.quote_currency, _context_status(valuation.sensitivities.basis_pv01_quote), formula="PV(basis +1bp) - base PV", description="Exposure to a one-basis-point cross-currency basis move.", source="Sensitivity engine")
    add("total_pv01_equity_bp", "Total PV01 / equity", "MARKET_RISK", pv01_equity_bp, "bp equity", _high_bad(pv01_equity_bp, Decimal("1"), Decimal("2")), formula="sum absolute PV01 / equity * 10,000", description="Curve and basis sensitivity relative to capital.", source="Sensitivity engine", target="< 1bp equity", warning_threshold=">= 1", fail_threshold=">= 2", polarity="HIGH_BAD")
    add("spot_move_attribution", "Spot-move attribution", "MARKET_RISK", attribution.spot_move_quote, contract.convention.quote_currency, _context_status(attribution.spot_move_quote), formula="direction * notional * (spot - contract rate)", description="Undiscounted spot component of current model P&L.", source="P&L attribution")
    add("curve_discount_attribution", "Curve discount attribution", "MARKET_RISK", attribution.curve_discount_quote, contract.convention.quote_currency, _context_status(attribution.curve_discount_quote), formula="undiscounted mark * (DF quote - 1)", description="PV impact from discounting the terminal mark.", source="P&L attribution")

    # Tail risk and stress.
    add("worst_stress_loss", "Worst stress loss", "TAIL_RISK", worst_loss, contract.convention.quote_currency, _high_bad(worst_stress_pct, Decimal("2"), Decimal("3")), formula="max(0,-minimum scenario total P&L)", description=f"Worst case: {worst_scenario.name}.", source="Scenario engine", priority="GUARDRAIL", polarity="HIGH_BAD")
    add("combined_stress_loss", "Combined adverse loss", "TAIL_RISK", max(ZERO, -combined_scenario.pnl_change_quote), contract.convention.quote_currency, _high_bad(_divide(max(ZERO, -combined_scenario.pnl_change_quote), equity) * ONE_HUNDRED, Decimal("2"), Decimal("3")), formula="-P&L under combined market + liquidity shock", description="Correlated adverse spot, curve, basis and liquidity scenario.", source="Scenario engine", polarity="HIGH_BAD")
    add("loss_scenario_count", "Loss-making scenarios", "TAIL_RISK", len(loss_scenarios), "count", _high_bad(Decimal(len(loss_scenarios)), Decimal("3"), Decimal("5")), formula="count(scenario P&L < 0)", description="Breadth of adverse outcomes in the configured scenario set.", source="Scenario engine", target="< 3", warning_threshold=">= 3", fail_threshold=">= 5", polarity="HIGH_BAD")
    add("best_scenario_gain", "Best scenario gain", "TAIL_RISK", max(ZERO, best_scenario.pnl_change_quote), contract.convention.quote_currency, _context_status(best_scenario.pnl_change_quote), formula="max scenario total P&L", description=f"Best case: {best_scenario.name}.", source="Scenario engine")
    payoff_asymmetry = _divide(max(ZERO, best_scenario.pnl_change_quote), worst_loss) if worst_loss else None
    add("stress_payoff_asymmetry", "Stress gain / loss asymmetry", "TAIL_RISK", payoff_asymmetry, "x", _low_bad_inclusive(payoff_asymmetry, Decimal("1"), Decimal("0.5")), formula="best scenario gain / worst scenario loss", description="Upside-to-downside balance across the stress grid.", source="Scenario engine", target="> 1x", warning_threshold="<= 1x", fail_threshold="<= 0.5x", polarity="LOW_BAD")
    add("historical_var", "Historical VaR 99%", "TAIL_RISK", var_quote, contract.convention.quote_currency, _high_bad(var_pct, Decimal("1.5"), Decimal("2")), formula="99th percentile empirical loss", description="Historical spot VaR used as a comparison metric.", source="Validated historical returns", target="< 1.5% equity", warning_threshold=">= 1.5%", fail_threshold=">= 2%", polarity="HIGH_BAD")
    add("historical_es", "Historical ES 97.5%", "TAIL_RISK", es_quote, contract.convention.quote_currency, _high_bad(es_pct, Decimal("2"), Decimal("3")), formula="mean loss beyond 97.5% empirical cutoff", description="Tail-average loss without unvalidated diversification benefit.", source="Validated historical returns", polarity="HIGH_BAD")
    add("es_var_ratio", "ES / VaR tail ratio", "TAIL_RISK", es_var_ratio, "x", _high_bad(es_var_ratio, Decimal("1.5"), Decimal("2")), formula="ES 97.5% / VaR 99%", description="Tail severity beyond the VaR point estimate.", source="Historical risk engine", target="< 1.5x", warning_threshold=">= 1.5x", fail_threshold=">= 2x", polarity="HIGH_BAD")
    add("historical_observations", "Valid risk observations", "TAIL_RISK", historical.observations, "count", _low_bad(Decimal(historical.observations), Decimal("500"), Decimal("250")), formula="count finite validated returns", description="Historical depth supporting VaR/ES.", source="Historical return validation", target=">= 500", warning_threshold="< 500", fail_threshold="< 250", polarity="LOW_BAD")
    add("stress_vs_es", "Worst stress / ES", "TAIL_RISK", _divide(worst_loss, es_quote) if es_quote else None, "x", _high_bad(_divide(worst_loss, es_quote) if es_quote else None, Decimal("3"), Decimal("5")), formula="worst deterministic loss / historical ES", description="Severity of designed stress relative to observed tail history.", source="Scenario + historical risk", polarity="HIGH_BAD")
    add("tail_worst_ratio", "Worst historical / ES", "TAIL_RISK", _divide(historical.worst_loss_quote, es_quote) if historical.available and es_quote else None, "x", _high_bad(_divide(historical.worst_loss_quote, es_quote) if historical.available and es_quote else None, Decimal("2"), Decimal("3")), formula="worst empirical loss / ES", description="Historical tail concentration indicator.", source="Historical risk engine", polarity="HIGH_BAD")

    # Liquidity, funding and quote health.
    add("spot_spread", "Spot bid-ask spread", "LIQUIDITY", spot_spread_bps, "bps", _high_bad(spot_spread_bps, Decimal("10"), Decimal("25")), formula="(spot ask - bid) / mid", description="Observable spot execution width.", source="Market snapshot", target="< 10 bps", warning_threshold=">= 10", fail_threshold=">= 25", polarity="HIGH_BAD")
    add("forward_spread", "Forward bid-ask spread", "LIQUIDITY", spread_bps, "bps", _high_bad(spread_bps, Decimal("10"), Decimal("25")), formula="(forward ask - bid) / mid", description="Observable outright-forward execution width.", source="Market snapshot", target="< 10 bps", warning_threshold=">= 10", fail_threshold=">= 25", polarity="HIGH_BAD")
    add("liquidity_adjustment", "Liquidity adjustment", "LIQUIDITY", market.liquidity_bps, "bps", _high_bad(market.liquidity_bps, Decimal("20"), Decimal("50")), formula="configured liquidity uncertainty adjustment", description="Model input widening fair-value uncertainty and edge noise.", source="Market snapshot", polarity="HIGH_BAD")
    add("source_dispersion", "Cross-source dispersion", "LIQUIDITY", market.cross_source_dispersion_bps, "bps", _high_bad(market.cross_source_dispersion_bps, Decimal("25"), Decimal("100")), formula="dispersion across comparable sources", description="Agreement of source observations after quote normalization.", source="Data-quality engine", target="< 25 bps", warning_threshold=">= 25", fail_threshold=">= 100", polarity="HIGH_BAD")
    add("source_agreement", "Source agreement score", "LIQUIDITY", source_agreement_score, "/100", _low_bad(source_agreement_score, Decimal("90"), Decimal("75")), formula="max(0, 100 - dispersion bps)", description="Readable complement to source dispersion.", source="Data-quality engine", polarity="LOW_BAD")
    add("spread_cost", "Half-spread cost", "LIQUIDITY", spread_cost_bps, "bps", _high_bad(spread_cost_bps, Decimal("6"), Decimal("12")), formula="abs(executable side - mid) / fair", description="Immediate directional entry cost.", source="Pricing engine", polarity="HIGH_BAD")
    add("non_spread_cost", "Non-spread costs", "LIQUIDITY", non_spread_cost_bps, "bps", _high_bad(non_spread_cost_bps, Decimal("8"), Decimal("15")), formula="slippage + funding + other + allocated fees", description="Modeled costs not visible in bid-ask spread.", source="Pricing assumptions", polarity="HIGH_BAD")
    add("funding_cost", "Funding cost amount", "LIQUIDITY", abs(attribution.funding_quote), contract.convention.quote_currency, _high_bad(_divide(abs(attribution.funding_quote), equity) * ONE_HUNDRED, Decimal("0.25"), Decimal("0.5")), formula="fair notional * funding bps", description="Funding drag allocated to the decision horizon.", source="P&L attribution", polarity="HIGH_BAD")
    add("spread_slippage_cost", "Spread + slippage amount", "LIQUIDITY", abs(attribution.spread_slippage_quote), contract.convention.quote_currency, _high_bad(_divide(abs(attribution.spread_slippage_quote), equity) * ONE_HUNDRED, Decimal("0.5"), Decimal("1")), formula="notional * (spread side cost + slippage)", description="Economic execution loss under current assumptions.", source="P&L attribution", polarity="HIGH_BAD")
    add("liquidity_stress_loss", "Liquidity-only stress loss", "LIQUIDITY", max(ZERO, -liquidity_scenario.pnl_change_quote) if liquidity_scenario else None, contract.convention.quote_currency, _high_bad(_divide(max(ZERO, -liquidity_scenario.pnl_change_quote), equity) * ONE_HUNDRED if liquidity_scenario else None, Decimal("0.5"), Decimal("1")), formula="incremental widened spread + stress slippage", description="Economic loss from execution deterioration without market move.", source="Scenario engine", polarity="HIGH_BAD")
    add("quote_age", "Quote age", "LIQUIDITY", quote_age_min, "minutes", _high_bad(quote_age_min, Decimal("10"), Decimal("30")), formula="as-of - observed_at", description="Age of the selected quote at dashboard calculation time.", source="Observation lineage", target="< 10 min", warning_threshold=">= 10", fail_threshold=">= 30", polarity="HIGH_BAD")
    add("expiry_headroom", "Data expiry headroom", "LIQUIDITY", expiry_headroom_min, "minutes", _low_bad_inclusive(expiry_headroom_min, Decimal("10"), ZERO), formula="expires_at - as-of", description="Time remaining before the selected snapshot becomes stale.", source="Observation lineage", target="> 10 min", warning_threshold="<= 10", fail_threshold="<= 0", polarity="LOW_BAD")

    # Portfolio and concentration.
    add("portfolio_positions", "Portfolio positions", "PORTFOLIO", len(calculations), "count", _context_status(Decimal(len(calculations))), formula="count positions", description="Positions included in the current portfolio aggregation.", source="Sample portfolio", scope="Portfolio")
    add("portfolio_net_usd", "Net directional exposure", "PORTFOLIO", net_directional_usd, "USD", _context_status(net_directional_usd), formula="sum direction * USD-equivalent market value", description="Directional net exposure; no correlation benefit applied.", source="Portfolio aggregation", scope="Portfolio")
    add("gross_leverage", "Gross exposure / capital", "PORTFOLIO", gross_leverage, "x", _high_bad(gross_leverage, Decimal("5"), Decimal("10")), formula="gross USD exposure / selected account equity USD", description="Conservative gross leverage proxy.", source="Portfolio aggregation", target="< 5x", warning_threshold=">= 5x", fail_threshold=">= 10x", polarity="HIGH_BAD", scope="Portfolio")
    add("portfolio_stress_usd", "Portfolio stress loss", "PORTFOLIO", stress_loss_usd, "USD", _high_bad(stress_capital_pct, Decimal("5"), Decimal("10")), formula="sum absolute position worst stress loss converted to USD", description="Conservative portfolio stress with zero diversification credit.", source="Portfolio aggregation", polarity="HIGH_BAD", scope="Portfolio")
    add("portfolio_stress_capital", "Portfolio stress / capital", "PORTFOLIO", stress_capital_pct, "%", _high_bad(stress_capital_pct, Decimal("5"), Decimal("10")), formula="portfolio stress USD / selected capital USD", description="Stress loss relative to available capital proxy.", source="Portfolio aggregation", target="< 5%", warning_threshold=">= 5%", fail_threshold=">= 10%", polarity="HIGH_BAD", scope="Portfolio")
    add("top_counterparty_share", "Top counterparty share", "PORTFOLIO", concentration_max.get("Counterparty"), "%", _high_bad(concentration_max.get("Counterparty"), Decimal("35"), Decimal("50")), formula="largest counterparty exposure / gross exposure", description="Single-name counterparty concentration.", source="Portfolio aggregation", target="< 35%", warning_threshold=">= 35%", fail_threshold=">= 50%", polarity="HIGH_BAD", scope="Portfolio")
    add("counterparty_hhi", "Counterparty HHI", "PORTFOLIO", counterparty_hhi, "index", _high_bad(counterparty_hhi, Decimal("2500"), Decimal("4000")), formula="sum(counterparty share²) * 10,000", description="Portfolio concentration index across counterparties.", source="Portfolio aggregation", polarity="HIGH_BAD", scope="Portfolio")
    add("top_currency_share", "Top base-currency share", "PORTFOLIO", concentration_max.get("Base currency"), "%", _high_bad(concentration_max.get("Base currency"), Decimal("50"), Decimal("70")), formula="largest base-currency exposure / gross exposure", description="Dominant base-currency risk share.", source="Portfolio aggregation", polarity="HIGH_BAD", scope="Portfolio")
    add("currency_hhi", "Currency HHI", "PORTFOLIO", currency_hhi, "index", _high_bad(currency_hhi, Decimal("3000"), Decimal("5000")), formula="sum(base currency share²) * 10,000", description="Concentration across base currencies.", source="Portfolio aggregation", polarity="HIGH_BAD", scope="Portfolio")
    add("ndf_share", "NDF exposure share", "PORTFOLIO", ndf_share, "%", _high_bad(ndf_share, Decimal("50"), Decimal("75")), formula="NDF market value / gross exposure", description="Settlement-type concentration in non-deliverable forwards.", source="Portfolio aggregation", polarity="HIGH_BAD", scope="Portfolio")
    add("top_tenor_share", "Top tenor bucket share", "PORTFOLIO", concentration_max.get("Tenor"), "%", _high_bad(concentration_max.get("Tenor"), Decimal("50"), Decimal("70")), formula="largest tenor exposure / gross exposure", description="Maturity concentration in a single tenor bucket.", source="Portfolio aggregation", polarity="HIGH_BAD", scope="Portfolio")
    add("top_venue_share", "Top venue share", "PORTFOLIO", concentration_max.get("Venue"), "%", _high_bad(concentration_max.get("Venue"), Decimal("50"), Decimal("70")), formula="largest venue exposure / gross exposure", description="Execution venue concentration.", source="Portfolio aggregation", polarity="HIGH_BAD", scope="Portfolio")

    # Limits, capital and headroom.
    add("risk_per_trade_util", "Risk-per-trade utilization", "LIMITS", risk_trade_util, "% limit", _high_bad(risk_trade_util, Decimal("80"), Decimal("100")), formula="planned risk % / 1% limit", description="Utilization of the per-decision risk budget.", source="Decision policy", target="< 80%", warning_threshold=">= 80%", fail_threshold=">= 100%", priority="GUARDRAIL", polarity="HIGH_BAD")
    add("stress_limit_util", "Stress-loss utilization", "LIMITS", stress_limit_util, "% limit", _high_bad(stress_limit_util, Decimal("80"), Decimal("100")), formula="worst stress % / 3% limit", description="Utilization of the worst-stress loss limit.", source="Scenario + decision policy", target="< 80%", warning_threshold=">= 80%", fail_threshold=">= 100%", priority="GUARDRAIL", polarity="HIGH_BAD")
    add("counterparty_limit_util", "Counterparty utilization", "LIMITS", counterparty_util, "% limit", _high_bad(counterparty_util, Decimal("80"), Decimal("100")), formula="top counterparty share / 40% provisional limit", description="Portfolio counterparty concentration against a provisional limit.", source="Portfolio aggregation", polarity="HIGH_BAD", scope="Portfolio")
    add("reward_risk_headroom", "Reward-risk headroom", "LIMITS", reward_risk_headroom, "x", _low_bad_inclusive(reward_risk_headroom, Decimal("0.4"), ZERO), formula="reward/risk - 2x minimum", description="Buffer above the minimum configured payoff ratio.", source="Decision policy", polarity="LOW_BAD")
    add("limit_breaches", "Limit breaches", "LIMITS", fail_limit_count, "count", _high_bad(Decimal(fail_limit_count), Decimal("1"), Decimal("1")), formula="count limit checks failed", description="Hard risk-policy breaches in the selected decision.", source="Decision policy", target="0", warning_threshold="> 0", fail_threshold="> 0", priority="GUARDRAIL", polarity="HIGH_BAD")
    add("limit_pass_rate", "Limit pass rate", "LIMITS", limit_pass_rate, "%", _low_bad(limit_pass_rate, Decimal("100"), Decimal("75")), formula="passed limit checks / all limit checks", description="Share of configured decision limits currently satisfied.", source="Decision policy", target="100%", warning_threshold="< 100%", fail_threshold="<= 75%", polarity="LOW_BAD")
    add("collateral_ratio", "Collateral / notional", "LIMITS", collateral_ratio, "%", _low_bad(collateral_ratio, Decimal("10"), Decimal("5")), formula="collateral quote / spot notional quote", description="Collateral coverage proxy for the selected contract.", source="Contract snapshot", target=">= 10%", warning_threshold="< 10%", fail_threshold="< 5%", polarity="LOW_BAD")
    add("uncovered_notional", "Uncovered notional", "LIMITS", uncovered_notional, contract.convention.quote_currency, _context_status(uncovered_notional), formula="max(0, spot notional - collateral)", description="Gross quote notional not covered by recorded collateral.", source="Contract snapshot")
    add("capital_buffer_after_stress", "Capital after worst stress", "LIMITS", equity - worst_loss, contract.convention.quote_currency, _low_bad(_divide(equity - worst_loss, equity) * ONE_HUNDRED, Decimal("97"), Decimal("95")), formula="account equity - worst stress loss", description="Capital remaining after the configured worst scenario.", source="Scenario + contract snapshot", polarity="LOW_BAD")

    # Data quality, model risk and operational settlement.
    add("quality_findings", "Quality findings", "DATA_QUALITY", len(findings), "count", _high_bad(Decimal(len(findings)), Decimal("1"), Decimal("3")), formula="count selected-snapshot findings", description="All data-quality findings attached to the calculation.", source="Data-quality engine", polarity="HIGH_BAD")
    add("critical_findings", "Critical findings", "DATA_QUALITY", severity_counts["CRITICAL"], "count", _high_bad(Decimal(severity_counts["CRITICAL"]), Decimal("1"), Decimal("1")), formula="count CRITICAL findings", description="Findings that invalidate pricing evidence.", source="Data-quality engine", target="0", warning_threshold="> 0", fail_threshold="> 0", priority="GUARDRAIL", polarity="HIGH_BAD")
    add("high_findings", "High findings", "DATA_QUALITY", severity_counts["HIGH"], "count", _high_bad(Decimal(severity_counts["HIGH"]), Decimal("1"), Decimal("1")), formula="count HIGH findings", description="Material quality exceptions requiring remediation.", source="Data-quality engine", polarity="HIGH_BAD")
    add("medium_findings", "Medium findings", "DATA_QUALITY", severity_counts["MEDIUM"], "count", _high_bad(Decimal(severity_counts["MEDIUM"]), Decimal("1"), Decimal("3")), formula="count MEDIUM findings", description="Warnings such as synthetic/reference-only source usage.", source="Data-quality engine", polarity="HIGH_BAD")
    add("convention_coverage", "Validated convention coverage", "DATA_QUALITY", convention_coverage, "% instruments", _low_bad(convention_coverage, Decimal("100"), Decimal("90")), formula="validated conventions / instruments", description="Share of loaded instruments eligible for pricing.", source="Instrument registry", target="100%", warning_threshold="< 100%", fail_threshold="< 90%", polarity="LOW_BAD", scope="Portfolio")
    add("curve_coverage", "Curve mapping coverage", "DATA_QUALITY", curve_coverage, "% instruments", _low_bad(curve_coverage, Decimal("100"), Decimal("90")), formula="instruments with base and quote curve IDs / total", description="Coverage of explicit discount curve mappings.", source="Instrument registry", polarity="LOW_BAD", scope="Portfolio")
    add("executable_source_coverage", "Executable-source coverage", "DATA_QUALITY", executable_source_coverage, "% instruments", _low_bad(executable_source_coverage, Decimal("100"), Decimal("50")), formula="BROKER or USER snapshots / instruments", description="Share backed by potentially executable sources.", source="Market lineage", target="100%", warning_threshold="< 100%", fail_threshold="< 50%", priority="GUARDRAIL", polarity="LOW_BAD", scope="Portfolio")
    add("synthetic_source_share", "Synthetic data share", "DATA_QUALITY", synthetic_share, "% instruments", _high_bad(synthetic_share, Decimal("1"), Decimal("50")), formula="synthetic snapshots / instruments", description="Simulation-only share; cannot produce trade-ready PASS.", source="Market lineage", target="0%", warning_threshold="> 0%", fail_threshold=">= 50%", priority="GUARDRAIL", polarity="HIGH_BAD", scope="Portfolio")
    add("history_coverage", "Historical depth coverage", "MODEL_RISK", history_coverage, "% of 500", _low_bad(history_coverage, Decimal("100"), Decimal("50")), formula="valid observations / recommended 500", description="Coverage of the recommended historical sample for tail metrics.", source="Historical risk validation", polarity="LOW_BAD")
    add("model_versions", "Active model versions", "MODEL_RISK", len({item.market.model_version for item in calculations}), "count", _high_bad(Decimal(len({item.market.model_version for item in calculations})), Decimal("2"), Decimal("3")), formula="distinct model versions in portfolio", description="Version fragmentation across current positions.", source="Model lineage", polarity="HIGH_BAD", scope="Portfolio")
    add("calculation_trace_depth", "Calculation trace steps", "MODEL_RISK", len(valuation.calculation_trace), "count", _low_bad(Decimal(len(valuation.calculation_trace)), Decimal("5"), Decimal("3")), formula="count stored calculation trace entries", description="Explainability trace coverage for the selected valuation.", source="Pricing engine", polarity="LOW_BAD")
    add("correlation_coverage", "Validated correlation coverage", "MODEL_RISK", ZERO, "% portfolio", _low_bad(ZERO, Decimal("80"), Decimal("50")), formula="positions covered by approved correlation history", description="Zero by design in MVP; no diversification credit is granted.", source="Risk governance", target=">= 80% before diversification", warning_threshold="< 80%", fail_threshold="< 50%", priority="GUARDRAIL", polarity="LOW_BAD", scope="Portfolio")
    add("diversification_credit", "Diversification benefit applied", "MODEL_RISK", ZERO, "%", "PASS", formula="approved diversification reduction / gross risk", description="Explicitly zero while correlation evidence is unvalidated.", source="Portfolio aggregation", target="0% until validated", priority="GUARDRAIL", scope="Portfolio")
    add("fair_band_calibration", "Fair-band backtest coverage", "MODEL_RISK", None, "%", "UNAVAILABLE", formula="realized outcomes inside stored fair-value band / completed cases", description="Unavailable until Decision Journal has enough realized outcomes.", source="Decision Journal", target="Calibrate after >= 30 outcomes", scope="Decision history")
    add("model_error", "Average model error", "MODEL_RISK", None, "bps", "UNAVAILABLE", formula="mean abs(outcome - stored fair) / stored fair", description="Unavailable until realized outcomes are recorded.", source="Decision Journal", scope="Decision history")
    add("settlement_definition", "Settlement definition completeness", "SETTLEMENT", settlement_complete, "%", _low_bad(settlement_complete, Decimal("100"), Decimal("100")), formula="required settlement fields present / required fields", description="Completeness of deliverable or NDF settlement configuration.", source="Contract specification", target="100%", warning_threshold="< 100%", fail_threshold="< 100%", priority="GUARDRAIL", polarity="LOW_BAD")
    add("days_to_fixing", "Days to NDF fixing", "SETTLEMENT", fixing_days, "days", _low_bad_inclusive(fixing_days, Decimal("5"), ZERO) if fixing_days is not None else "PASS", formula="fixing date - valuation date", description="Operational horizon to the configured fixing date.", source="NDF settlement definition", polarity="LOW_BAD")
    add("fixing_source_present", "Fixing source configured", "SETTLEMENT", Decimal("100") if not contract.ndf or contract.ndf.fixing_source else ZERO, "%", "PASS" if not contract.ndf or contract.ndf.fixing_source else "FAIL", formula="required fixing source present", description="Named fixing source for NDF settlement.", source="NDF settlement definition", priority="GUARDRAIL")
    add("disruption_rule_present", "Disruption fallback configured", "SETTLEMENT", Decimal("100") if not contract.ndf or contract.ndf.disruption_fallback else ZERO, "%", "PASS" if not contract.ndf or contract.ndf.disruption_fallback else "FAIL", formula="required disruption rule present", description="Fallback workflow for unavailable or disrupted fixing.", source="NDF settlement definition", priority="GUARDRAIL")
    add("trade_ready", "Trade-ready evidence", "DECISION", Decimal("100") if selected.decision.trade_ready else ZERO, "%", "PASS" if selected.decision.trade_ready else "WARN", formula="PASS decision AND verified BROKER/USER source", description="Evidence readiness only; never an order recommendation.", source="Decision rule engine", priority="GUARDRAIL")
    add("decision_reasons", "Decision exceptions", "DECISION", len(selected.decision.reasons), "count", _high_bad(Decimal(len(selected.decision.reasons)), Decimal("1"), Decimal("3")), formula="count decision rationale items", description="Number of reasons explaining current PASS/WARN/FAIL.", source="Decision rule engine", polarity="HIGH_BAD")

    # Risk limit utilization rows used by the chart and operational follow-up.
    limit_rows = [
        ("Risk / trade", risk_trade_util, "Planned loss versus 1% equity limit"),
        ("Worst stress", stress_limit_util, "Worst scenario versus 3% equity limit"),
        ("Historical VaR", _divide(var_pct or ZERO, Decimal("2")) * ONE_HUNDRED, "VaR versus 2% equity provisional limit"),
        ("Expected Shortfall", _divide(es_pct or ZERO, Decimal("3")) * ONE_HUNDRED, "ES versus 3% equity provisional limit"),
        ("Counterparty", counterparty_util, "Largest counterparty versus 40% limit"),
        ("Liquidity", _divide(market.liquidity_bps, Decimal("20")) * ONE_HUNDRED, "Liquidity adjustment versus 20 bps limit"),
        ("Quote age", _divide(quote_age_min, Decimal("30")) * ONE_HUNDRED, "Quote age versus 30-minute expiry"),
        ("Data quality", ONE_HUNDRED - data_quality_score, "Consumed quality-risk budget"),
    ]
    limit_utilization = [
        {
            "name": name,
            "utilization_pct": value,
            "headroom_pct": ONE_HUNDRED - value,
            "status": _high_bad(value, Decimal("80"), Decimal("100")),
            "definition": definition,
        }
        for name, value, definition in limit_rows
    ]

    sensitivities = [
        {
            "factor": "Spot -1%",
            "loss_quote": abs(valuation.sensitivities.fx_delta_quote_per_spot_unit * market.spot_mid * Decimal("0.01")),
            "equity_pct": abs(valuation.sensitivities.fx_delta_quote_per_spot_unit * market.spot_mid * Decimal("0.01")) / equity * ONE_HUNDRED,
            "direction": "LOSS" if contract.direction.sign > ZERO else "GAIN",
        },
        {"factor": "Base curve +1bp", "loss_quote": max(ZERO, -valuation.sensitivities.base_curve_pv01_quote), "equity_pct": abs(valuation.sensitivities.base_curve_pv01_quote) / equity * ONE_HUNDRED, "direction": "LOSS" if valuation.sensitivities.base_curve_pv01_quote < ZERO else "GAIN"},
        {"factor": "Quote curve +1bp", "loss_quote": max(ZERO, -valuation.sensitivities.quote_curve_pv01_quote), "equity_pct": abs(valuation.sensitivities.quote_curve_pv01_quote) / equity * ONE_HUNDRED, "direction": "LOSS" if valuation.sensitivities.quote_curve_pv01_quote < ZERO else "GAIN"},
        {"factor": "Basis +1bp", "loss_quote": max(ZERO, -valuation.sensitivities.basis_pv01_quote), "equity_pct": abs(valuation.sensitivities.basis_pv01_quote) / equity * ONE_HUNDRED, "direction": "LOSS" if valuation.sensitivities.basis_pv01_quote < ZERO else "GAIN"},
        {"factor": "Liquidity stress", "loss_quote": max(ZERO, -liquidity_scenario.pnl_change_quote) if liquidity_scenario else ZERO, "equity_pct": max(ZERO, -liquidity_scenario.pnl_change_quote) / equity * ONE_HUNDRED if liquidity_scenario else ZERO, "direction": "LOSS"},
    ]

    scenario_matrix = []
    risk_heatmap = []
    for item in scenarios:
        pnl_pct = item.pnl_change_quote / equity * ONE_HUNDRED
        scenario_matrix.append(
            {
                **item.to_dict(),
                "pnl_equity_pct": pnl_pct,
                "status": _high_bad(max(ZERO, -pnl_pct), Decimal("2"), Decimal("3")),
                "primary_driver": "Liquidity" if item.liquidity_cost_quote > abs(item.market_pnl_change_quote) else "Market",
            }
        )
        shock = item.shocks
        risk_heatmap.append(
            {
                "scenario": item.name,
                "cells": [
                    {"factor": "Spot", "intensity": max(Decimal("-100"), min(Decimal("100"), _decimal(shock["spot_pct"]) / Decimal("0.05") * ONE_HUNDRED))},
                    {"factor": "Base curve", "intensity": max(Decimal("-100"), min(Decimal("100"), _decimal(shock["base_rate_bps"])))},
                    {"factor": "Quote curve", "intensity": max(Decimal("-100"), min(Decimal("100"), _decimal(shock["quote_rate_bps"])))},
                    {"factor": "Basis", "intensity": max(Decimal("-100"), min(Decimal("100"), _decimal(shock["basis_bps"]) * Decimal("2")))},
                    {"factor": "Liquidity", "intensity": min(Decimal("100"), max(ZERO, (_decimal(shock["spread_multiplier"]) - Decimal("1")) * Decimal("50") + _divide(item.liquidity_cost_quote, equity) * Decimal("5000")))},
                ],
                "pnl_equity_pct": pnl_pct,
            }
        )

    # 30-point synthetic history for UI/measurement scaffolding. It is always labeled simulation.
    trend = []
    for index in range(30):
        days_ago = 29 - index
        cyclical = Decimal(str(math.sin(index * 0.47)))
        event = Decimal("1") if index in {8, 21} else ZERO
        trend.append(
            {
                "date": (as_of.date() - timedelta(days=days_ago)).isoformat(),
                "var_pct": max(ZERO, (var_pct or Decimal("0.5")) * (Decimal("1") + cyclical * Decimal("0.12") + event * Decimal("0.25"))),
                "es_pct": max(ZERO, (es_pct or Decimal("0.8")) * (Decimal("1") + cyclical * Decimal("0.10") + event * Decimal("0.32"))),
                "worst_stress_pct": max(ZERO, worst_stress_pct * (Decimal("1") + cyclical * Decimal("0.08") + event * Decimal("0.18"))),
                "limit_utilization_pct": max(ZERO, stress_limit_util * (Decimal("1") + cyclical * Decimal("0.06") + event * Decimal("0.15"))),
                "liquidity_bps": max(ZERO, market.liquidity_bps * (Decimal("1") + cyclical * Decimal("0.20") + event * Decimal("0.7"))),
                "data_quality_score": max(ZERO, data_quality_score - event * Decimal("12") - abs(cyclical) * Decimal("2")),
                "edge_bps": opportunity.executable_edge_bps * (Decimal("1") + cyclical * Decimal("0.22") - event * Decimal("0.18")),
            }
        )

    cases: list[dict[str, Any]] = []

    def add_case(case_id: str, title: str, category: str, status: str, severity: str, trigger: str, observed: str, threshold: str, impact: str, action: str, evidence: str, horizon: str = "CURRENT") -> None:
        cases.append({"id": case_id, "title": title, "category": category, "status": status, "severity": severity, "trigger": trigger, "observed": observed, "threshold": threshold, "impact": impact, "action": action, "evidence": evidence, "horizon": horizon})

    add_case("STRESS_LIMIT", "Worst stress vượt risk appetite", "Market risk", "ACTIVE" if worst_stress_pct >= Decimal("3") else "WATCH" if worst_stress_pct >= Decimal("2") else "CLEAR", "CRITICAL" if worst_stress_pct >= Decimal("3") else "HIGH", "Worst stress / equity", f"{worst_stress_pct:.2f}%", "WARN 2%; ACTIVE 3%", "Capital drawdown dưới combined market/liquidity shock.", "Giảm notional, hedge delta/curve hoặc tăng stress budget có phê duyệt.", worst_scenario.name)
    add_case("REVERSE_STRESS", "Reverse-stress breakpoint quá gần", "Tail risk", "ACTIVE" if abs(reverse_pct) <= Decimal("2") else "WATCH" if abs(reverse_pct) <= Decimal("3") else "CLEAR", "HIGH", "Adverse spot move consumes 3% equity", f"{abs(reverse_pct):.2f}%", "WATCH <=3%; ACTIVE <=2%", "Biên an toàn nhỏ trước khi chạm loss limit.", "Thu nhỏ position hoặc đặt invalidation sớm hơn breakpoint.", "Linear FX delta reverse stress")
    add_case("TAIL_RATIO", "ES/VaR cho thấy tail dày", "Tail risk", "ACTIVE" if es_var_ratio and es_var_ratio >= Decimal("2") else "WATCH" if es_var_ratio and es_var_ratio >= Decimal("1.5") else "CLEAR" if es_var_ratio else "UNAVAILABLE", "HIGH", "ES / VaR", f"{es_var_ratio:.2f}x" if es_var_ratio else "Unavailable", "WATCH 1.5x; ACTIVE 2x", "VaR có thể đánh giá thấp loss severity ngoài quantile.", "Ưu tiên ES, historical worst và designed stress trong sizing.", f"{historical.observations} observations")
    add_case("LIQUIDITY_STRESS", "Liquidity-only execution loss", "Liquidity", "ACTIVE" if liquidity_scenario and -liquidity_scenario.pnl_change_quote / equity * ONE_HUNDRED >= Decimal("1") else "WATCH" if liquidity_scenario and liquidity_scenario.pnl_change_quote < ZERO else "CLEAR", "HIGH", "Spread x2 + stress slippage", f"{max(ZERO, -liquidity_scenario.pnl_change_quote) if liquidity_scenario else ZERO:,.0f} {contract.convention.quote_currency}", "WATCH >0; ACTIVE >=1% equity", "Executable edge và exit economics suy giảm dù spot không đổi.", "Tăng liquidity reserve, giảm notional hoặc tránh window thanh khoản yếu.", "Liquidity stress scenario")
    add_case("COST_EDGE", "Chi phí tiêu thụ phần lớn gross gap", "Execution", "ACTIVE" if cost_consumption_pct is not None and cost_consumption_pct >= ONE_HUNDRED else "WATCH" if cost_consumption_pct is not None and cost_consumption_pct >= Decimal("50") else "CLEAR", "HIGH", "All-in cost / gross gap", f"{cost_consumption_pct:.1f}%" if cost_consumption_pct is not None else "Unavailable", "WATCH 50%; ACTIVE 100%", "Model edge có thể không đủ bù execution uncertainty.", "Xác nhận broker quote, fees, funding và slippage trước khi lưu case.", "Pricing attribution")
    add_case("FAIR_BAND", "Executable edge nhỏ so với FV uncertainty", "Model risk", "WATCH" if opportunity.executable_edge_bps <= fair_band_width_bps else "CLEAR", "MEDIUM", "Edge bps versus band width", f"{opportunity.executable_edge_bps:.2f} / {fair_band_width_bps:.2f} bps", "WATCH edge <= band width", "Signal có thể nằm trong vùng model/data uncertainty.", "Yêu cầu thêm nguồn curve/quote hoặc nâng minimum edge threshold.", "Fair-value range")
    add_case("SOURCE_DISPERSION", "Nguồn giá không đồng thuận", "Data quality", "ACTIVE" if market.cross_source_dispersion_bps >= Decimal("100") else "WATCH" if market.cross_source_dispersion_bps >= Decimal("25") else "CLEAR", "HIGH", "Cross-source dispersion", f"{market.cross_source_dispersion_bps} bps", "WATCH 25; ACTIVE 100 bps", "Fair value và executable quote có thể không cùng market state.", "Đối chiếu timestamp, quotation direction, unit và maturity.", market.source_name)
    add_case("STALE_QUOTE", "Quote đã stale hoặc sắp hết hạn", "Data quality", "ACTIVE" if expiry_headroom_min <= ZERO else "WATCH" if expiry_headroom_min <= Decimal("10") else "CLEAR", "CRITICAL", "Expires-at headroom", f"{expiry_headroom_min:.1f} min", "WATCH <=10; ACTIVE <=0", "Không được dùng snapshot hết hạn cho decision-ready output.", "Refresh/import observation mới và rerun valuation.", market.expires_at.isoformat())
    add_case("SYNTHETIC_DATA", "Portfolio đang dùng simulation data", "Evidence", "ACTIVE" if synthetic_share > ZERO else "CLEAR", "HIGH", "Synthetic source share", f"{synthetic_share:.0f}%", "ACTIVE >0%", "Không thể tạo trade-ready PASS.", "Import broker/user quote có provenance và quality checks.", "Market lineage")
    add_case("EXECUTABLE_SOURCE", "Thiếu executable broker/user source", "Evidence", "ACTIVE" if executable_source_coverage < Decimal("50") else "WATCH" if executable_source_coverage < ONE_HUNDRED else "CLEAR", "CRITICAL", "Executable-source coverage", f"{executable_source_coverage:.0f}%", "WATCH <100%; ACTIVE <50%", "Bid/ask hiện tại chỉ là reference hoặc simulation.", "Bổ sung verified bid/ask và source timestamps.", "Source precedence policy")
    add_case("CONVENTION", "Convention chưa được xác nhận", "Model governance", "ACTIVE" if convention_coverage < ONE_HUNDRED else "CLEAR", "CRITICAL", "Validated convention coverage", f"{convention_coverage:.0f}%", "ACTIVE <100%", "Pair thiếu convention phải bị khóa pricing.", "Xác nhận BASE/QUOTE, calendars, dates, day count và settlement.", "Instrument registry")
    add_case("CURVE_MAPPING", "Curve mapping không đầy đủ", "Model governance", "ACTIVE" if curve_coverage < Decimal("90") else "WATCH" if curve_coverage < ONE_HUNDRED else "CLEAR", "HIGH", "Curve mapping coverage", f"{curve_coverage:.0f}%", "WATCH <100%; ACTIVE <90%", "Forward/PV có thể dùng curve sai đồng tiền hoặc collateral regime.", "Bổ sung base/quote curve IDs và lineage.", "Instrument registry")
    add_case("CORRELATION", "Correlation history chưa đủ tin cậy", "Portfolio", "WATCH", "HIGH", "Validated correlation coverage", "0%", ">=80% before diversification", "Không được giảm gross risk bằng diversification benefit.", "Giữ conservative aggregation; thu thập >=500 aligned observations.", "Diversification credit = 0")
    add_case("COUNTERPARTY", "Counterparty concentration cao", "Concentration", "ACTIVE" if concentration_max.get("Counterparty", ZERO) >= Decimal("50") else "WATCH" if concentration_max.get("Counterparty", ZERO) >= Decimal("35") else "CLEAR", "HIGH", "Top counterparty share", f"{concentration_max.get('Counterparty', ZERO):.1f}%", "WATCH 35%; ACTIVE 50%", "Default/settlement exposure tập trung vào một counterparty.", "Phân bổ venue/counterparty hoặc giảm gross exposure.", "Portfolio aggregation")
    add_case("CURRENCY_CONCENTRATION", "Base-currency concentration cao", "Concentration", "ACTIVE" if concentration_max.get("Base currency", ZERO) >= Decimal("70") else "WATCH" if concentration_max.get("Base currency", ZERO) >= Decimal("50") else "CLEAR", "HIGH", "Top base currency share", f"{concentration_max.get('Base currency', ZERO):.1f}%", "WATCH 50%; ACTIVE 70%", "Portfolio nhạy mạnh với một currency factor.", "Hedge hoặc phân bổ exposure theo currency bucket.", "Portfolio aggregation")
    add_case("TENOR_CONCENTRATION", "Tenor concentration cao", "Concentration", "ACTIVE" if concentration_max.get("Tenor", ZERO) >= Decimal("70") else "WATCH" if concentration_max.get("Tenor", ZERO) >= Decimal("50") else "CLEAR", "MEDIUM", "Top tenor share", f"{concentration_max.get('Tenor', ZERO):.1f}%", "WATCH 50%; ACTIVE 70%", "Roll/fixing/liquidity risk dồn vào cùng maturity window.", "Phân bổ maturity hoặc tăng stress quanh fixing dates.", "Portfolio aggregation")
    add_case("SETTLEMENT_MIX", "NDF settlement concentration", "Settlement", "ACTIVE" if ndf_share >= Decimal("75") else "WATCH" if ndf_share >= Decimal("50") else "CLEAR", "MEDIUM", "NDF share", f"{ndf_share:.1f}%", "WATCH 50%; ACTIVE 75%", "Fixing và settlement disruption có thể tạo correlated operational risk.", "Kiểm tra fixing calendars, source và fallback cho từng NDF.", "Portfolio aggregation")
    add_case("FIXING_DEFINITION", "NDF fixing definition thiếu", "Settlement", "ACTIVE" if contract.ndf and not contract.ndf.fixing_source else "CLEAR", "CRITICAL", "Fixing source", contract.ndf.fixing_source if contract.ndf else "Deliverable", "Required for NDF", "Không thể xác định cash settlement đáng tin cậy.", "Cấu hình fixing source/date/settlement currency.", "Contract specification")
    add_case("DISRUPTION_RULE", "Fixing disruption fallback thiếu", "Settlement", "ACTIVE" if contract.ndf and not contract.ndf.disruption_fallback else "CLEAR", "HIGH", "Disruption fallback", contract.ndf.disruption_fallback if contract.ndf else "Not applicable", "Required for NDF", "Không có quy trình xử lý khi fixing không công bố.", "Cấu hình MANUAL_REVIEW hoặc approved fallback.", "Contract specification")
    add_case("BASIS_RISK", "Basis sensitivity lớn", "Market risk", "ACTIVE" if abs(valuation.sensitivities.basis_pv01_quote) / equity * Decimal("10000") >= Decimal("2") else "WATCH" if abs(valuation.sensitivities.basis_pv01_quote) / equity * Decimal("10000") >= Decimal("1") else "CLEAR", "MEDIUM", "Basis PV01 / equity", f"{abs(valuation.sensitivities.basis_pv01_quote) / equity * Decimal('10000'):.2f} bp equity", "WATCH 1; ACTIVE 2", "Cross-currency funding/basis move có thể làm lệch fair value.", "Stress basis riêng và kiểm tra basis source.", "Sensitivity engine")
    add_case("CURVE_OFFSET", "Curve PV01 offset có thể không bền", "Market risk", "WATCH" if abs(valuation.sensitivities.base_curve_pv01_quote + valuation.sensitivities.quote_curve_pv01_quote) < pv01_total * Decimal("0.1") else "CLEAR", "MEDIUM", "Net versus gross curve PV01", f"net {valuation.sensitivities.base_curve_pv01_quote + valuation.sensitivities.quote_curve_pv01_quote:,.0f}", "WATCH when net <10% gross", "Small net PV01 may hide large opposing curve legs.", "Theo dõi gross PV01 và stress non-parallel moves.", "Sensitivity engine")
    add_case("EVENT_RISK", "Official macro event calendar chưa được nạp", "Event risk", "UNAVAILABLE", "MEDIUM", "Upcoming official events", "Unavailable", "WARN when high-impact event inside horizon", "Không thể tự động hạ decision status theo event proximity.", "Nạp calendar SBV/Fed/ECB có timestamp chính thức.", "Context adapter")
    add_case("MODEL_DRIFT", "Model drift chưa đủ outcome để đo", "Model risk", "UNAVAILABLE", "MEDIUM", "Average model error", "Unavailable", "Require >=30 completed cases", "Không thể biết fair value đang bias theo thời gian.", "Ghi outcome và review coverage/error theo model version.", "Decision Journal")
    add_case("BACKTEST_COVERAGE", "Decision backtest coverage thấp", "Decision quality", "UNAVAILABLE", "MEDIUM", "Completed decision outcomes", "0", "Minimum 30", "Không đo được realized edge, band coverage và WARN/FAIL calibration.", "Ghi outcome cho các decision cases đã hết horizon.", "Decision Journal")
    add_case("LIMIT_BREACH", "Một hoặc nhiều hard limit bị breach", "Limits", "ACTIVE" if fail_limit_count else "CLEAR", "CRITICAL", "Failed limit checks", str(fail_limit_count), "ACTIVE >0", "Decision phải giữ FAIL cho tới khi breach được xử lý.", "Giảm sizing hoặc thay đổi setup có audit trail.", "Decision policy")
    add_case("REWARD_RISK", "Reward/risk không đủ", "Limits", "ACTIVE" if reward_risk < Decimal("2") else "WATCH" if reward_risk < Decimal("2.4") else "CLEAR", "HIGH", "Reward / risk", f"{reward_risk:.2f}x", "WATCH <2.4x; ACTIVE <2x", "Expected payoff không bù đủ planned loss.", "Điều chỉnh entry/target/stop hoặc bỏ setup.", "Decision policy")
    add_case("QUOTE_CROSSED", "Bid/ask crossed hoặc non-positive", "Data quality", "ACTIVE" if market.spot_bid > market.spot_ask or market.forward_bid > market.forward_ask or min(market.spot_bid, market.spot_ask, market.forward_bid, market.forward_ask) <= ZERO else "CLEAR", "CRITICAL", "Quote structural validation", "Valid" if market.spot_bid <= market.spot_ask and market.forward_bid <= market.forward_ask else "Invalid", "ACTIVE on crossed/non-positive", "Pricing result invalid.", "Reject row and repair quotation/unit mapping.", "Data-quality engine")
    add_case("HISTORY_DEPTH", "Historical sample chưa đủ khuyến nghị", "Model risk", "ACTIVE" if historical.observations < 250 else "WATCH" if historical.observations < 500 else "CLEAR", "HIGH", "Valid observations", str(historical.observations), "WATCH <500; ACTIVE <250", "VaR/ES không khả dụng hoặc kém ổn định.", "Bổ sung clean aligned observations; không nội suy thiếu history.", "Historical risk validation")

    case_summary = {
        "active": sum(1 for item in cases if item["status"] == "ACTIVE"),
        "watch": sum(1 for item in cases if item["status"] == "WATCH"),
        "clear": sum(1 for item in cases if item["status"] == "CLEAR"),
        "unavailable": sum(1 for item in cases if item["status"] == "UNAVAILABLE"),
        "critical_active": sum(1 for item in cases if item["status"] == "ACTIVE" and item["severity"] == "CRITICAL"),
    }
    metrics[0]["value"] = case_summary["active"]
    metrics[0]["available"] = True
    metrics[0]["status"] = _high_bad(Decimal(case_summary["active"]), Decimal("1"), Decimal("3"))
    metrics[0]["target"] = "0"
    metrics[0]["warning_threshold"] = ">= 1"
    metrics[0]["fail_threshold"] = ">= 3"

    metric_summary = {
        "total": len(metrics),
        "pass": sum(1 for item in metrics if item["status"] == "PASS"),
        "warn": sum(1 for item in metrics if item["status"] == "WARN"),
        "fail": sum(1 for item in metrics if item["status"] == "FAIL"),
        "unavailable": sum(1 for item in metrics if item["status"] == "UNAVAILABLE"),
        "categories": len({item["category"] for item in metrics}),
    }
    category_summary = []
    for category, label in CATEGORY_LABELS.items():
        subset = [item for item in metrics if item["category"] == category]
        category_summary.append(
            {
                "id": category,
                "label": label,
                "count": len(subset),
                "pass": sum(1 for item in subset if item["status"] == "PASS"),
                "warn": sum(1 for item in subset if item["status"] == "WARN"),
                "fail": sum(1 for item in subset if item["status"] == "FAIL"),
                "unavailable": sum(1 for item in subset if item["status"] == "UNAVAILABLE"),
            }
        )

    return {
        "as_of": as_of,
        "mode": "SIMULATION",
        "metric_summary": metric_summary,
        "category_summary": category_summary,
        "kpis": metrics,
        "case_summary": case_summary,
        "risk_cases": cases,
        "trend": trend,
        "limit_utilization": limit_utilization,
        "concentrations": concentration_rows,
        "sensitivities": sensitivities,
        "scenario_matrix": scenario_matrix,
        "risk_factor_heatmap": risk_heatmap,
        "portfolio_rows": portfolio_rows,
        "methodology": {
            "trend": "Deterministic 30-day illustrative backcast generated from the current synthetic snapshot; not observed market history.",
            "portfolio_currency": "Position market values and stress losses converted to USD using sample spot cross-rates.",
            "diversification": "No diversification benefit applied because correlation history is unvalidated.",
            "thresholds": "Provisional MVP operating thresholds; configure and approve before live use.",
        },
    }
