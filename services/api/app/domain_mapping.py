from __future__ import annotations

from aegis_domain.models import (
    CostAssumptions,
    CurrencyPairConvention,
    Direction,
    FxContractSpec,
    MarketDataSnapshot,
    NdfSettlementSpec,
    SettlementType,
    SourceKind,
)

from .schemas import ValuationRequest


def build_domain(request: ValuationRequest):
    convention = CurrencyPairConvention(
        pair=request.convention.pair,
        base_currency=request.convention.base_currency,
        quote_currency=request.convention.quote_currency,
        validated=request.convention.validated,
        spot_lag=request.convention.spot_lag,
        day_count=request.convention.day_count,
        compounding=request.convention.compounding,
        business_day_convention=request.convention.business_day_convention,
        calendar_names=tuple(request.convention.calendar_names),
        base_curve_id=request.convention.base_curve_id,
        quote_curve_id=request.convention.quote_curve_id,
        source=request.convention.source,
    )
    ndf = None
    if request.contract.ndf:
        ndf = NdfSettlementSpec(**request.contract.ndf.model_dump())
    contract = FxContractSpec(
        convention=convention,
        direction=Direction(request.contract.direction),
        notional_base=request.contract.notional_base,
        contract_rate=request.contract.contract_rate,
        trade_date=request.contract.trade_date,
        value_date=request.contract.value_date,
        maturity_date=request.contract.maturity_date,
        settlement_type=SettlementType(request.contract.settlement_type),
        ndf=ndf,
        counterparty=request.contract.counterparty,
        venue=request.contract.venue,
        fees_quote=request.contract.fees_quote,
        collateral_quote=request.contract.collateral_quote,
        account_equity_quote=request.contract.account_equity_quote,
    )
    market = MarketDataSnapshot(
        pair=request.market.pair,
        spot_bid=request.market.spot_bid,
        spot_ask=request.market.spot_ask,
        forward_bid=request.market.forward_bid,
        forward_ask=request.market.forward_ask,
        base_discount_factor=request.market.base_discount_factor,
        quote_discount_factor=request.market.quote_discount_factor,
        observed_at=request.market.observed_at,
        ingested_at=request.market.ingested_at,
        effective_at=request.market.effective_at,
        expires_at=request.market.expires_at,
        source_kind=SourceKind(request.market.source_kind),
        source_name=request.market.source_name,
        tenor=request.market.tenor,
        basis_bps=request.market.basis_bps,
        liquidity_bps=request.market.liquidity_bps,
        cross_source_dispersion_bps=request.market.cross_source_dispersion_bps,
        source_url=request.market.source_url,
        model_version=request.market.model_version,
    )
    costs = CostAssumptions(**request.costs.model_dump())
    return convention, contract, market, costs
