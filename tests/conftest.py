from __future__ import annotations

import os
import shutil
import tempfile
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal


# API modules create their SQLite engine at import time. Give every pytest process
# its own disposable database before any test module imports app.main/database.
_TEST_DATA_DIR = tempfile.mkdtemp(prefix="aegis-tests-")
os.environ["AEGIS_LOCAL_DATA_DIR"] = _TEST_DATA_DIR
os.environ["AEGIS_DATABASE_URL"] = f"sqlite:///{(_TEST_DATA_DIR + '/aegis-test.db').replace(chr(92), '/')}"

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


def pytest_sessionfinish(session, exitstatus):
    del session, exitstatus
    shutil.rmtree(_TEST_DATA_DIR, ignore_errors=True)


@pytest.fixture
def convention() -> CurrencyPairConvention:
    return CurrencyPairConvention(
        pair="USD/VND",
        base_currency="USD",
        quote_currency="VND",
        validated=True,
        day_count="ACT/365F",
    )


@pytest.fixture
def contract(convention: CurrencyPairConvention) -> FxContractSpec:
    today = date(2026, 7, 20)
    maturity = today + timedelta(days=92)
    return FxContractSpec(
        convention=convention,
        direction=Direction.LONG_BASE,
        notional_base=Decimal("100000"),
        contract_rate=Decimal("25070"),
        trade_date=today,
        value_date=today + timedelta(days=2),
        maturity_date=maturity,
        settlement_type=SettlementType.NDF,
        ndf=NdfSettlementSpec(
            settlement_currency="USD",
            fixing_source="VND FX (VND02)",
            fixing_date=maturity - timedelta(days=2),
            settlement_date=maturity,
        ),
        fees_quote=Decimal("500000"),
        account_equity_quote=Decimal("2000000000"),
    )


@pytest.fixture
def market() -> MarketDataSnapshot:
    now = datetime(2026, 7, 20, 12, tzinfo=timezone.utc)
    return MarketDataSnapshot(
        pair="USD/VND",
        spot_bid=Decimal("24990"),
        spot_ask=Decimal("25010"),
        forward_bid=Decimal("25060"),
        forward_ask=Decimal("25080"),
        base_discount_factor=Decimal("0.99255583"),
        quote_discount_factor=Decimal("0.98765432"),
        observed_at=now,
        ingested_at=now + timedelta(seconds=5),
        effective_at=now,
        expires_at=now + timedelta(minutes=30),
        source_kind=SourceKind.USER,
        source_name="Test fixture",
        tenor="3M",
        liquidity_bps=Decimal("2.5"),
        cross_source_dispersion_bps=Decimal("4"),
    )
