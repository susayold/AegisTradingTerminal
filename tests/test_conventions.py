from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from aegis_domain.conventions import adjust_business_day, advance_business_days, discount_factor, year_fraction


def test_business_day_roll_variants():
    saturday = date(2026, 1, 31)
    assert adjust_business_day(saturday, "FOLLOWING") == date(2026, 2, 2)
    assert adjust_business_day(saturday, "MODIFIED_FOLLOWING") == date(2026, 1, 30)
    assert adjust_business_day(date(2026, 2, 1), "PRECEDING") == date(2026, 1, 30)
    assert adjust_business_day(date(2026, 2, 1), "MODIFIED_PRECEDING") == date(2026, 2, 2)
    assert adjust_business_day(saturday, "UNADJUSTED") == saturday
    with pytest.raises(ValueError, match="unsupported"):
        adjust_business_day(saturday, "INVALID")


def test_business_day_advance_respects_holidays():
    friday = date(2026, 7, 17)
    monday_holiday = date(2026, 7, 20)
    assert advance_business_days(friday, 1, {monday_holiday}) == date(2026, 7, 21)
    assert advance_business_days(date(2026, 7, 21), -1, {monday_holiday}) == friday
    assert advance_business_days(date(2026, 7, 18), 0) == date(2026, 7, 20)


def test_day_count_variants():
    start = date(2026, 1, 15)
    end = date(2026, 7, 15)
    assert year_fraction(start, end, "ACT/360") == Decimal("181") / Decimal("360")
    assert year_fraction(start, end, "ACT/365F") == Decimal("181") / Decimal("365")
    assert year_fraction(start, end, "30/360") == Decimal("0.5")
    assert year_fraction(end, start, "ACT/360") < 0
    with pytest.raises(ValueError, match="unsupported"):
        year_fraction(start, end, "ACT/ACT")


def test_compounding_variants_and_guards():
    simple = discount_factor("0.05", "0.5", "SIMPLE")
    continuous = discount_factor("0.05", "0.5", "CONTINUOUS")
    annual = discount_factor("0.05", "0.5", "ANNUAL")
    assert Decimal("0") < simple < Decimal("1")
    assert Decimal("0") < continuous < Decimal("1")
    assert Decimal("0") < annual < Decimal("1")
    with pytest.raises(ValueError, match="negative"):
        discount_factor("0.05", "-1", "SIMPLE")
    with pytest.raises(ValueError, match="denominator"):
        discount_factor("-2", "1", "SIMPLE")
    with pytest.raises(ValueError, match="base"):
        discount_factor("-2", "1", "ANNUAL")
    with pytest.raises(ValueError, match="unsupported"):
        discount_factor("0.05", "1", "MONTHLY")
