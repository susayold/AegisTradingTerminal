from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from .models import Direction, SettlementType, decimal, jsonable


@dataclass(frozen=True, slots=True)
class PositionExposure:
    pair: str
    base_currency: str
    quote_currency: str
    direction: Direction
    notional_base: Decimal
    spot: Decimal
    counterparty: str
    tenor: str
    settlement_type: SettlementType
    worst_stress_loss_quote: Decimal = Decimal("0")
    venue: str = "OTC"

    def __post_init__(self) -> None:
        object.__setattr__(self, "notional_base", decimal(self.notional_base))
        object.__setattr__(self, "spot", decimal(self.spot))
        object.__setattr__(self, "worst_stress_loss_quote", decimal(self.worst_stress_loss_quote))


def aggregate_portfolio(positions: Iterable[PositionExposure]) -> dict:
    positions = tuple(positions)
    net_base: dict[str, Decimal] = defaultdict(Decimal)
    gross_quote: dict[str, Decimal] = defaultdict(Decimal)
    by_counterparty: dict[str, Decimal] = defaultdict(Decimal)
    by_tenor: dict[str, Decimal] = defaultdict(Decimal)
    by_settlement: dict[str, Decimal] = defaultdict(Decimal)
    by_venue: dict[str, Decimal] = defaultdict(Decimal)
    total_stress = Decimal("0")
    for position in positions:
        signed_notional = position.direction.sign * position.notional_base
        quote_value = abs(position.notional_base * position.spot)
        net_base[position.base_currency] += signed_notional
        gross_quote[position.quote_currency] += quote_value
        by_counterparty[position.counterparty] += quote_value
        by_tenor[position.tenor] += quote_value
        by_settlement[position.settlement_type.value] += quote_value
        by_venue[position.venue] += quote_value
        total_stress += abs(position.worst_stress_loss_quote)
    return jsonable(
        {
            "positions": len(positions),
            "net_base_exposure": dict(net_base),
            "gross_quote_exposure": dict(gross_quote),
            "counterparty_concentration": dict(by_counterparty),
            "tenor_mix": dict(by_tenor),
            "settlement_mix": dict(by_settlement),
            "venue_concentration": dict(by_venue),
            "conservative_worst_stress_loss": total_stress,
            "diversification_credit_applied": False,
        }
    )
