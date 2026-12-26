from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest
from hypothesis import given, strategies as st

from aegis_domain.models import CostAssumptions, CurrencyPairConvention, Direction, SettlementType
from aegis_domain.pricing import ndf_cash_settlement, price_fx_forward


def test_quote_convention_requires_base_quote_match():
    with pytest.raises(ValueError, match="BASE/QUOTE"):
        CurrencyPairConvention(pair="VND/USD", base_currency="USD", quote_currency="VND", validated=True)


def test_discount_factor_fair_forward(contract, market):
    result = price_fx_forward(contract, market, CostAssumptions())
    expected = market.spot_mid * market.base_discount_factor / market.quote_discount_factor
    assert abs(result.fair_forward - expected) < Decimal("0.000001")
    assert result.calculation_trace


def test_pnl_attribution_reconciles_to_accounting_pv(contract, market):
    result = price_fx_forward(
        contract,
        market,
        CostAssumptions(slippage_bps="2", funding_bps="3", other_cost_bps="1"),
    )
    attribution = result.pnl_attribution
    reconciled = (
        attribution.spot_move_quote
        + attribution.carry_quote
        + attribution.curve_discount_quote
        + attribution.basis_quote
        + attribution.fees_quote
    )
    assert abs(reconciled - result.present_value_quote) < Decimal("0.000001")
    assert attribution.accounting_pv_quote == result.present_value_quote
    assert attribution.economic_pnl_after_costs_quote < attribution.accounting_pv_quote


def test_long_uses_ask_and_short_uses_bid(contract, market):
    long_result = price_fx_forward(contract, market)
    short_contract = replace(contract, direction=Direction.SHORT_BASE)
    short_result = price_fx_forward(short_contract, market)
    assert long_result.opportunity.market_entry == market.forward_ask
    assert short_result.opportunity.market_entry == market.forward_bid


def test_long_short_pv_symmetry_without_fees(contract, market):
    long_contract = replace(contract, fees_quote=Decimal("0"))
    short_contract = replace(long_contract, direction=Direction.SHORT_BASE)
    long_result = price_fx_forward(long_contract, market)
    short_result = price_fx_forward(short_contract, market)
    assert long_result.present_value_quote == -short_result.present_value_quote


def test_ndf_cash_settlement_in_base_currency(contract):
    amount, currency = ndf_cash_settlement(contract, Decimal("25500"))
    expected = contract.notional_base * (Decimal("25500") - contract.contract_rate) / Decimal("25500")
    assert currency == "USD"
    assert amount == expected


def test_ndf_cash_settlement_in_quote_currency(contract):
    quote_ndf = replace(contract.ndf, settlement_currency="VND")
    quote_contract = replace(contract, ndf=quote_ndf)
    amount, currency = ndf_cash_settlement(quote_contract, Decimal("25500"))
    assert currency == "VND"
    assert amount == contract.notional_base * (Decimal("25500") - contract.contract_rate)


def test_ndf_settlement_rejects_deliverable(contract):
    deliverable = replace(contract, settlement_type=SettlementType.DELIVERABLE, ndf=None)
    with pytest.raises(ValueError, match="NDF contract"):
        ndf_cash_settlement(deliverable, 25000)


@given(
    spot=st.decimals(min_value="0.0001", max_value="100000", allow_nan=False, allow_infinity=False, places=6),
    base_df=st.decimals(min_value="0.8", max_value="1.2", allow_nan=False, allow_infinity=False, places=8),
    quote_df=st.decimals(min_value="0.8", max_value="1.2", allow_nan=False, allow_infinity=False, places=8),
)
def test_forward_inversion_round_trip(spot, base_df, quote_df):
    forward = spot * base_df / quote_df
    inverse_forward = (Decimal("1") / spot) * quote_df / base_df
    assert abs(forward * inverse_forward - Decimal("1")) < Decimal("0.0000000001")


@pytest.mark.parametrize("basis", [-100, 0, 100])
@pytest.mark.parametrize("direction", [Direction.LONG_BASE, Direction.SHORT_BASE])
def test_delta_matches_spot_repricing(contract, market, basis, direction):
    contract = replace(contract, direction=direction)
    market = replace(market, basis_bps=Decimal(basis))
    up = replace(market, spot_bid=market.spot_bid + 1, spot_ask=market.spot_ask + 1)
    base = price_fx_forward(contract, market)
    change = price_fx_forward(contract, up).present_value_quote - base.present_value_quote
    assert abs(base.sensitivities.fx_delta_quote_per_spot_unit - change) < Decimal("1e-14")
