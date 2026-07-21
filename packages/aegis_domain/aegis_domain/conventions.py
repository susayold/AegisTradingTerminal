from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, localcontext
from typing import Iterable


def is_business_day(value: date, holidays: Iterable[date] = ()) -> bool:
    return value.weekday() < 5 and value not in set(holidays)


def adjust_business_day(value: date, convention: str, holidays: Iterable[date] = ()) -> date:
    convention = convention.upper()
    holiday_set = set(holidays)
    if convention == "UNADJUSTED" or is_business_day(value, holiday_set):
        return value
    if convention in {"FOLLOWING", "MODIFIED_FOLLOWING"}:
        adjusted = value
        while not is_business_day(adjusted, holiday_set):
            adjusted += timedelta(days=1)
        if convention == "MODIFIED_FOLLOWING" and adjusted.month != value.month:
            return adjust_business_day(value, "PRECEDING", holiday_set)
        return adjusted
    if convention in {"PRECEDING", "MODIFIED_PRECEDING"}:
        adjusted = value
        while not is_business_day(adjusted, holiday_set):
            adjusted -= timedelta(days=1)
        if convention == "MODIFIED_PRECEDING" and adjusted.month != value.month:
            return adjust_business_day(value, "FOLLOWING", holiday_set)
        return adjusted
    raise ValueError(f"unsupported business-day convention: {convention}")


def advance_business_days(value: date, days: int, holidays: Iterable[date] = ()) -> date:
    holiday_set = set(holidays)
    if days == 0:
        return adjust_business_day(value, "FOLLOWING", holiday_set)
    direction = 1 if days > 0 else -1
    remaining = abs(days)
    current = value
    while remaining:
        current += timedelta(days=direction)
        if is_business_day(current, holiday_set):
            remaining -= 1
    return current


def year_fraction(start: date, end: date, day_count: str) -> Decimal:
    if end < start:
        return -year_fraction(end, start, day_count)
    day_count = day_count.upper()
    if day_count == "ACT/360":
        return Decimal((end - start).days) / Decimal("360")
    if day_count in {"ACT/365", "ACT/365F"}:
        return Decimal((end - start).days) / Decimal("365")
    if day_count in {"30/360", "30E/360"}:
        start_day = min(start.day, 30)
        end_day = min(end.day, 30)
        days = (end.year - start.year) * 360 + (end.month - start.month) * 30 + end_day - start_day
        return Decimal(days) / Decimal("360")
    raise ValueError(f"unsupported day-count convention: {day_count}")


def discount_factor(rate: Decimal | str | float, years: Decimal | str | float, compounding: str) -> Decimal:
    rate_value = Decimal(str(rate))
    time_value = Decimal(str(years))
    compounding = compounding.upper()
    if time_value < 0:
        raise ValueError("years cannot be negative")
    if compounding == "SIMPLE":
        denominator = Decimal("1") + rate_value * time_value
        if denominator <= 0:
            raise ValueError("simple-compounding denominator must be positive")
        return Decimal("1") / denominator
    if compounding == "CONTINUOUS":
        with localcontext() as context:
            context.prec = 34
            return (-rate_value * time_value).exp()
    if compounding in {"ANNUAL", "COMPOUNDED"}:
        if Decimal("1") + rate_value <= 0:
            raise ValueError("annual-compounding base must be positive")
        with localcontext() as context:
            context.prec = 34
            return (Decimal("1") + rate_value) ** (-time_value)
    raise ValueError(f"unsupported compounding convention: {compounding}")
