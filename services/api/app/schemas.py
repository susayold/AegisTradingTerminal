from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class ApiModel(BaseModel):
    model_config = ConfigDict(use_enum_values=True)


class ConventionInput(ApiModel):
    pair: str
    base_currency: str
    quote_currency: str
    validated: bool = False
    spot_lag: int = 2
    day_count: str = "ACT/365F"
    compounding: str = "SIMPLE"
    business_day_convention: str = "MODIFIED_FOLLOWING"
    calendar_names: list[str] = Field(default_factory=list)
    base_curve_id: str = ""
    quote_curve_id: str = ""
    source: str = "User configured"

    @field_validator("pair", "base_currency", "quote_currency")
    @classmethod
    def uppercase_codes(cls, value: str) -> str:
        return value.upper().strip()


class NdfInput(ApiModel):
    settlement_currency: str
    fixing_source: str
    fixing_date: date
    settlement_date: date
    disruption_fallback: str = "MANUAL_REVIEW"


class ContractInput(ApiModel):
    direction: Literal["LONG_BASE", "SHORT_BASE"]
    notional_base: Decimal = Field(gt=0)
    contract_rate: Decimal = Field(gt=0)
    trade_date: date
    value_date: date
    maturity_date: date
    settlement_type: Literal["DELIVERABLE", "NDF"]
    ndf: NdfInput | None = None
    counterparty: str = "UNSPECIFIED"
    venue: str = "OTC"
    fees_quote: Decimal = Decimal("0")
    collateral_quote: Decimal = Decimal("0")
    account_equity_quote: Decimal = Decimal("0")


class MarketInput(ApiModel):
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
    source_kind: Literal["BROKER", "USER", "OFFICIAL", "PUBLIC", "SYNTHETIC"]
    source_name: str
    tenor: str
    basis_bps: Decimal = Decimal("0")
    liquidity_bps: Decimal = Decimal("0")
    cross_source_dispersion_bps: Decimal = Decimal("0")
    source_url: str | None = None
    model_version: str = "aegis-fx-0.1.0"


class CostInput(ApiModel):
    slippage_bps: Decimal = Decimal("0")
    funding_bps: Decimal = Decimal("0")
    other_cost_bps: Decimal = Decimal("0")


class ValuationRequest(ApiModel):
    convention: ConventionInput
    contract: ContractInput
    market: MarketInput
    costs: CostInput = Field(default_factory=CostInput)


class ScenarioInput(ApiModel):
    name: str
    spot_pct: Decimal = Decimal("0")
    base_rate_bps: Decimal = Decimal("0")
    quote_rate_bps: Decimal = Decimal("0")
    basis_bps: Decimal = Decimal("0")
    spread_multiplier: Decimal = Decimal("1")
    slippage_bps: Decimal = Decimal("0")


class ScenarioRequest(ValuationRequest):
    scenarios: list[ScenarioInput]


class HistoricalRiskRequest(ValuationRequest):
    spot_returns: list[Decimal]
    min_observations: int = Field(default=250, ge=50, le=5000)


class ReverseStressRequest(ValuationRequest):
    loss_limit_quote: Decimal = Field(gt=0)


class PositionInput(ApiModel):
    pair: str
    base_currency: str
    quote_currency: str
    direction: Literal["LONG_BASE", "SHORT_BASE"]
    notional_base: Decimal = Field(gt=0)
    spot: Decimal = Field(gt=0)
    counterparty: str = "UNSPECIFIED"
    venue: str = "OTC"
    tenor: str
    settlement_type: Literal["DELIVERABLE", "NDF"]
    worst_stress_loss_quote: Decimal = Decimal("0")


class PortfolioRiskRequest(ApiModel):
    positions: list[PositionInput] = Field(min_length=1, max_length=5000)
    max_conservative_stress_loss_quote: Decimal | None = Field(default=None, gt=0)
    max_counterparty_concentration_quote: Decimal | None = Field(default=None, gt=0)


class DecisionCreate(ApiModel):
    instrument: str
    status: Literal["PASS", "WARN", "FAIL"]
    thesis: str = Field(min_length=3, max_length=4000)
    invalidation_condition: str = Field(min_length=3, max_length=4000)
    horizon: str = Field(min_length=1, max_length=64)
    target_rate: Decimal | None = None
    stop_rate: Decimal | None = None
    snapshot: dict[str, Any]
    result: dict[str, Any]
    model_version: str = "aegis-fx-0.1.0"
    notes: str = Field(default="", max_length=4000)
    decision_type: Literal["NEW_EXPOSURE", "HEDGE", "REDUCE", "ROLL", "NO_ACTION"] = "NEW_EXPOSURE"
    confidence: int = Field(default=0, ge=0, le=100)
    alternative_hypothesis: str = Field(default="", max_length=4000)
    expected_path: str = Field(default="", max_length=4000)
    owner: str = Field(default="LOCAL_USER", min_length=2, max_length=128)
    review_date: date | None = None
    snapshot_id: str | None = None
    policy_version: str = "aegis-policy-1.0"
    approval_status: Literal["NOT_REQUIRED", "PENDING", "APPROVED", "REJECTED"] = "NOT_REQUIRED"
    risk_acknowledged: bool = False


class DecisionOutcome(ApiModel):
    outcome_rate: Decimal
    outcome_pnl: Decimal
    notes: str = Field(default="", max_length=4000)


class SnapshotAction(ApiModel):
    actor: str = Field(default="LOCAL_USER", min_length=2, max_length=128)


class PositionSizingRequest(ApiModel):
    current_notional: Decimal = Field(gt=0)
    account_equity_quote: Decimal = Field(gt=0)
    entry_rate: Decimal = Field(gt=0)
    stop_rate: Decimal = Field(gt=0)
    risk_budget_pct: Decimal = Field(default=Decimal("1"), gt=0, le=100)
    worst_stress_loss_quote: Decimal = Field(default=Decimal("0"), ge=0)
    max_stress_pct: Decimal = Field(default=Decimal("5"), gt=0, le=100)
    current_counterparty_exposure_quote: Decimal = Field(default=Decimal("0"), ge=0)
    max_counterparty_exposure_quote: Decimal | None = Field(default=None, gt=0)


class RiskOverrideCreate(ApiModel):
    decision_id: str | None = None
    instrument: str
    limit_name: str = Field(min_length=2, max_length=128)
    reason: str = Field(min_length=10, max_length=4000)
    owner: str = Field(min_length=2, max_length=128)
    expires_at: datetime
    policy_version: str = "aegis-policy-1.0"


class RiskOverrideReview(ApiModel):
    approver: str = Field(min_length=2, max_length=128)
    status: Literal["APPROVED", "REJECTED"]


class ModelRegistryInput(ApiModel):
    id: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=128)
    version: str = Field(min_length=1, max_length=64)
    status: Literal["DRAFT", "VALIDATED", "RESTRICTED", "RETIRED"] = "DRAFT"
    owner: str = Field(min_length=2, max_length=128)
    approved_use: str = Field(min_length=3, max_length=4000)
    limitations: str = Field(min_length=3, max_length=4000)
    metrics: dict[str, Any] = Field(default_factory=dict)
    last_validated_at: datetime | None = None
    next_validation_at: datetime | None = None


class OfficialEventInput(ApiModel):
    source: str = Field(min_length=2, max_length=128)
    title: str = Field(min_length=3, max_length=1000)
    url: str | None = None
    currencies: list[str] = Field(min_length=1, max_length=20)
    event_type: str = Field(min_length=2, max_length=64)
    starts_at: datetime
    materiality: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"
    status: Literal["SCHEDULED", "CONFIRMED", "COMPLETED", "CANCELLED"] = "SCHEDULED"


class NewsAnalysis(ApiModel):
    affected_currencies: list[str]
    event_type: str
    stance: Literal["HAWKISH", "DOVISH", "RISK_ON", "RISK_OFF", "MIXED", "NEUTRAL"]
    horizon: Literal["INTRADAY", "SHORT", "MEDIUM", "LONG", "UNKNOWN"]
    relevance: int = Field(ge=0, le=100)
    novelty: int = Field(ge=0, le=100)
    confidence: int = Field(ge=0, le=100)
    summary_vi: str
    citations: list[HttpUrl]
    limitations: list[str] = Field(default_factory=list)
