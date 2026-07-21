from __future__ import annotations

import csv
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from aegis_domain.models import (
    CurrencyPairConvention,
    Direction,
    FxContractSpec,
    MarketDataSnapshot,
    NdfSettlementSpec,
    SettlementType,
    SourceKind,
)
from aegis_domain.pricing import price_fx_forward


ROOT = Path(__file__).resolve().parents[1]


def _golden_inputs(pair: str):
    conventions = {item["pair"]: item for item in json.loads((ROOT / "data/sample/instruments.json").read_text(encoding="utf-8"))}
    with (ROOT / "data/sample/market_quotes.csv").open(encoding="utf-8", newline="") as handle:
        row = next(item for item in csv.DictReader(handle) if item["pair"] == pair)
    item = conventions[pair]
    convention = CurrencyPairConvention(
        pair=pair,
        base_currency=item["base_currency"],
        quote_currency=item["quote_currency"],
        validated=item["validated"],
        day_count=item["day_count"],
    )
    today = date(2026, 7, 20)
    maturity = today + timedelta(days=92)
    settlement = SettlementType(row["settlement_type"])
    ndf = None
    if settlement is SettlementType.NDF:
        ndf = NdfSettlementSpec(
            settlement_currency=convention.base_currency,
            fixing_source="VND FX (VND02)",
            fixing_date=maturity - timedelta(days=2),
            settlement_date=maturity,
        )
    contract = FxContractSpec(
        convention=convention,
        direction=Direction(row["direction"]),
        notional_base="100000",
        contract_rate=(Decimal(row["forward_bid"]) + Decimal(row["forward_ask"])) / Decimal("2"),
        trade_date=today,
        value_date=today + timedelta(days=2),
        maturity_date=maturity,
        settlement_type=settlement,
        ndf=ndf,
    )
    observed = datetime(2026, 7, 20, 12, tzinfo=timezone.utc)
    market = MarketDataSnapshot(
        pair=pair,
        spot_bid=row["spot_bid"],
        spot_ask=row["spot_ask"],
        forward_bid=row["forward_bid"],
        forward_ask=row["forward_ask"],
        base_discount_factor=row["base_discount_factor"],
        quote_discount_factor=row["quote_discount_factor"],
        observed_at=observed,
        effective_at=observed,
        ingested_at=observed,
        expires_at=observed + timedelta(hours=1),
        source_kind=SourceKind.SYNTHETIC,
        source_name="Golden fixture",
        tenor=row["tenor"],
        basis_bps=row["basis_bps"],
    )
    return contract, market


@pytest.mark.parametrize("pair", ["USD/VND", "EUR/USD", "USD/JPY"])
def test_golden_forward_matches_independent_discount_factor_implementation(pair):
    contract, market = _golden_inputs(pair)
    result = price_fx_forward(contract, market)
    independent = ((market.spot_bid + market.spot_ask) / Decimal("2")) * market.base_discount_factor / market.quote_discount_factor
    tolerance = Decimal("0.0000000001") * max(Decimal("1"), abs(independent))
    assert abs(result.fair_forward - independent) <= tolerance


def test_golden_ndf_is_distinct_from_deliverable_settlement_currency():
    contract, market = _golden_inputs("USD/VND")
    ndf = price_fx_forward(contract, market)
    deliverable = price_fx_forward(
        FxContractSpec(
            convention=contract.convention,
            direction=contract.direction,
            notional_base=contract.notional_base,
            contract_rate=contract.contract_rate,
            trade_date=contract.trade_date,
            value_date=contract.value_date,
            maturity_date=contract.maturity_date,
            settlement_type=SettlementType.DELIVERABLE,
        ),
        market,
    )
    assert ndf.settlement_currency == "USD"
    assert deliverable.settlement_currency == "VND"
    assert ndf.present_value_settlement == ndf.present_value_quote / ndf.fair_forward
