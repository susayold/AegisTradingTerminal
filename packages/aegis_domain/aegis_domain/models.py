from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from enum import StrEnum
from typing import Any

from .conventions import year_fraction


ZERO = Decimal("0")
ONE = Decimal("1")
BPS = Decimal("10000")


def decimal(value: Decimal | str | int | float) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def jsonable(value: Any) -> Any:
    """Convert domain values to deterministic JSON-safe primitives."""
    if is_dataclass(value):
        return {key: jsonable(item) for key, item in asdict(value).items()}
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    return value


class Direction(StrEnum):
    LONG_BASE = "LONG_BASE"
    SHORT_BASE = "SHORT_BASE"

    @property
    def sign(self) -> Decimal:
        return ONE if self is Direction.LONG_BASE else Decimal("-1")


class SettlementType(StrEnum):
    DELIVERABLE = "DELIVERABLE"
    NDF = "NDF"


class SourceKind(StrEnum):
    BROKER = "BROKER"
    USER = "USER"
    OFFICIAL = "OFFICIAL"
    PUBLIC = "PUBLIC"
    SYNTHETIC = "SYNTHETIC"


class DecisionStatus(StrEnum):
    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"


class Severity(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


@dataclass(frozen=True, slots=True)
class DataQualityFinding:
    code: str
    severity: Severity
    message: str
    field: str | None = None


@dataclass(frozen=True, slots=True)
class CurrencyPairConvention:
    pair: str
    base_currency: str
    quote_currency: str
    validated: bool
    spot_lag: int = 2
    day_count: str = "ACT/365F"
    compounding: str = "SIMPLE"
    business_day_convention: str = "MODIFIED_FOLLOWING"
    calendar_names: tuple[str, ...] = field(default_factory=tuple)
    base_curve_id: str = ""
    quote_curve_id: str = ""
    source: str = "Aegis packaged convention"

    def __post_init__(self) -> None:
        pair = self.pair.upper().strip()
        base = self.base_currency.upper().strip()
        quote = self.quote_currency.upper().strip()
        if pair != f"{base}/{quote}":
            raise ValueError("pair must equal BASE/QUOTE")
        if len(base) != 3 or len(quote) != 3 or not base.isalpha() or not quote.isalpha():
            raise ValueError("currencies must be three-letter ISO-style codes")
        if base == quote:
            raise ValueError("base and quote currencies must differ")
        if self.spot_lag < 0:
            raise ValueError("spot_lag cannot be negative")
        object.__setattr__(self, "pair", pair)
        object.__setattr__(self, "base_currency", base)
        object.__setattr__(self, "quote_currency", quote)
        object.__setattr__(self, "base_curve_id", self.base_curve_id or f"{base}-OIS")
        object.__setattr__(self, "quote_curve_id", self.quote_curve_id or f"{quote}-OIS")


@dataclass(frozen=True, slots=True)
class NdfSettlementSpec:
    settlement_currency: str
    fixing_source: str
    fixing_date: date
    settlement_date: date
    disruption_fallback: str = "MANUAL_REVIEW"

    def __post_init__(self) -> None:
        object.__setattr__(self, "settlement_currency", self.settlement_currency.upper())
        if not self.fixing_source.strip():
            raise ValueError("NDF fixing source is required")
        if self.settlement_date < self.fixing_date:
            raise ValueError("settlement date cannot precede fixing date")


@dataclass(frozen=True, slots=True)
class FxContractSpec:
    convention: CurrencyPairConvention
    direction: Direction
    notional_base: Decimal
    contract_rate: Decimal
    trade_date: date
    value_date: date
    maturity_date: date
    settlement_type: SettlementType
    ndf: NdfSettlementSpec | None = None
    counterparty: str = "UNSPECIFIED"
    venue: str = "OTC"
    fees_quote: Decimal = ZERO
    collateral_quote: Decimal = ZERO
    account_equity_quote: Decimal = ZERO

    def __post_init__(self) -> None:
        object.__setattr__(self, "notional_base", decimal(self.notional_base))
        object.__setattr__(self, "contract_rate", decimal(self.contract_rate))
        object.__setattr__(self, "fees_quote", decimal(self.fees_quote))
        object.__setattr__(self, "collateral_quote", decimal(self.collateral_quote))
        object.__setattr__(self, "account_equity_quote", decimal(self.account_equity_quote))
        if self.notional_base <= ZERO:
            raise ValueError("notional_base must be positive")
        if self.contract_rate <= ZERO:
            raise ValueError("contract_rate must be positive")
        if self.value_date < self.trade_date or self.maturity_date < self.value_date:
            raise ValueError("contract dates are out of order")
        if self.settlement_type is SettlementType.NDF and self.ndf is None:
            raise ValueError("NDF settlement specification is required")
        if self.settlement_type is SettlementType.DELIVERABLE and self.ndf is not None:
            raise ValueError("deliverable contract cannot carry NDF settlement specification")

    @property
    def time_to_maturity_years(self) -> Decimal:
        return year_fraction(self.value_date, self.maturity_date, self.convention.day_count)


@dataclass(frozen=True, slots=True)
class MarketDataSnapshot:
    pair: str
    spot_bid: Decimal
    spot_ask: Decimal
    forward_bid: Decimal
    forward_ask: Decimal
    base_discount_factor: Decimal
    quote_discount_factor: Decimal
    observed_at: datetime
    ingested_at: datetime
    effective_at: datetime
    expires_at: datetime
    source_kind: SourceKind
    source_name: str
    tenor: str
    basis_bps: Decimal = ZERO
    liquidity_bps: Decimal = ZERO
    cross_source_dispersion_bps: Decimal = ZERO
    source_url: str | None = None
    model_version: str = "aegis-fx-0.1.0"

    def __post_init__(self) -> None:
        for field_name in (
            "spot_bid",
            "spot_ask",
            "forward_bid",
            "forward_ask",
            "base_discount_factor",
            "quote_discount_factor",
            "basis_bps",
            "liquidity_bps",
            "cross_source_dispersion_bps",
        ):
            object.__setattr__(self, field_name, decimal(getattr(self, field_name)))
        object.__setattr__(self, "pair", self.pair.upper())

    @property
    def spot_mid(self) -> Decimal:
        return (self.spot_bid + self.spot_ask) / Decimal("2")

    @property
    def forward_mid(self) -> Decimal:
        return (self.forward_bid + self.forward_ask) / Decimal("2")


@dataclass(frozen=True, slots=True)
class CostAssumptions:
    slippage_bps: Decimal = ZERO
    funding_bps: Decimal = ZERO
    other_cost_bps: Decimal = ZERO

    def __post_init__(self) -> None:
        object.__setattr__(self, "slippage_bps", decimal(self.slippage_bps))
        object.__setattr__(self, "funding_bps", decimal(self.funding_bps))
        object.__setattr__(self, "other_cost_bps", decimal(self.other_cost_bps))
        if min(self.slippage_bps, self.funding_bps, self.other_cost_bps) < ZERO:
            raise ValueError("cost assumptions cannot be negative")


@dataclass(frozen=True, slots=True)
class SensitivitySet:
    fx_delta_quote_per_spot_unit: Decimal
    base_curve_pv01_quote: Decimal
    quote_curve_pv01_quote: Decimal
    basis_pv01_quote: Decimal


@dataclass(frozen=True, slots=True)
class PnlAttribution:
    spot_move_quote: Decimal
    carry_quote: Decimal
    curve_discount_quote: Decimal
    basis_quote: Decimal
    spread_slippage_quote: Decimal
    fees_quote: Decimal
    funding_quote: Decimal
    other_costs_quote: Decimal
    accounting_pv_quote: Decimal
    economic_pnl_after_costs_quote: Decimal


@dataclass(frozen=True, slots=True)
class ExecutableOpportunity:
    direction: Direction
    market_mid: Decimal
    market_entry: Decimal
    fair_value: Decimal
    gross_gap_mid: Decimal
    spread_cost_per_base: Decimal
    non_spread_cost_per_base: Decimal
    executable_edge_per_base: Decimal
    executable_edge_bps: Decimal
    executable_edge_quote: Decimal
    breakeven_rate: Decimal
    edge_to_noise_ratio: Decimal | None


@dataclass(frozen=True, slots=True)
class ValuationResult:
    pair: str
    settlement_type: SettlementType
    fair_forward: Decimal
    fair_value_low: Decimal
    fair_value_high: Decimal
    forward_points: Decimal
    present_value_quote: Decimal
    present_value_settlement: Decimal
    settlement_currency: str
    opportunity: ExecutableOpportunity
    sensitivities: SensitivitySet
    pnl_attribution: PnlAttribution
    carry_quote: Decimal
    basis_adjustment_quote: Decimal
    fee_quote: Decimal
    calculation_trace: tuple[str, ...]
    assumptions: tuple[str, ...]
    model_version: str

    def to_dict(self) -> dict[str, Any]:
        return jsonable(self)
