from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from .models import (
    CurrencyPairConvention,
    DataQualityFinding,
    FxContractSpec,
    MarketDataSnapshot,
    Severity,
    SourceKind,
)


def evaluate_market_data(
    convention: CurrencyPairConvention,
    contract: FxContractSpec,
    market: MarketDataSnapshot,
    *,
    now: datetime | None = None,
) -> tuple[DataQualityFinding, ...]:
    now = now or datetime.now(timezone.utc)
    findings: list[DataQualityFinding] = []

    if market.pair != convention.pair:
        findings.append(DataQualityFinding("PAIR_MISMATCH", Severity.CRITICAL, "Market pair không khớp contract convention.", "pair"))
    if not convention.validated:
        findings.append(DataQualityFinding("CONVENTION_UNVALIDATED", Severity.CRITICAL, "Cặp tiền chưa có convention được kiểm chứng.", "convention"))
    if min(market.spot_bid, market.spot_ask, market.forward_bid, market.forward_ask) <= 0:
        findings.append(DataQualityFinding("NON_POSITIVE_QUOTE", Severity.CRITICAL, "Bid/ask phải lớn hơn 0.", "quotes"))
    if market.spot_bid > market.spot_ask:
        findings.append(DataQualityFinding("SPOT_CROSSED", Severity.CRITICAL, "Spot bid lớn hơn spot ask.", "spot"))
    if market.forward_bid > market.forward_ask:
        findings.append(DataQualityFinding("FORWARD_CROSSED", Severity.CRITICAL, "Forward bid lớn hơn forward ask.", "forward"))
    if not (Decimal("0") < market.base_discount_factor < Decimal("2")):
        findings.append(DataQualityFinding("BASE_DF_INVALID", Severity.CRITICAL, "Base discount factor nằm ngoài miền hợp lệ.", "base_discount_factor"))
    if not (Decimal("0") < market.quote_discount_factor < Decimal("2")):
        findings.append(DataQualityFinding("QUOTE_DF_INVALID", Severity.CRITICAL, "Quote discount factor nằm ngoài miền hợp lệ.", "quote_discount_factor"))
    if market.observed_at > now:
        findings.append(DataQualityFinding("FUTURE_TIMESTAMP", Severity.HIGH, "Observation timestamp nằm trong tương lai.", "observed_at"))
    if market.expires_at <= now:
        findings.append(DataQualityFinding("STALE_DATA", Severity.CRITICAL, "Dữ liệu đã quá thời hạn sử dụng.", "expires_at"))
    if market.ingested_at < market.observed_at:
        findings.append(DataQualityFinding("INGESTION_ORDER", Severity.HIGH, "Ingestion timestamp sớm hơn observation timestamp.", "ingested_at"))
    if market.effective_at > market.expires_at:
        findings.append(DataQualityFinding("EFFECTIVE_AFTER_EXPIRY", Severity.HIGH, "Effective timestamp sau expiry.", "effective_at"))
    if market.cross_source_dispersion_bps >= Decimal("100"):
        findings.append(DataQualityFinding("SOURCE_CONFLICT_CRITICAL", Severity.CRITICAL, "Các nguồn chênh lệch từ 100 bps.", "cross_source_dispersion_bps"))
    elif market.cross_source_dispersion_bps >= Decimal("25"):
        findings.append(DataQualityFinding("SOURCE_CONFLICT", Severity.HIGH, "Các nguồn chênh lệch đáng kể.", "cross_source_dispersion_bps"))
    if market.liquidity_bps >= Decimal("50"):
        findings.append(DataQualityFinding("LOW_LIQUIDITY", Severity.HIGH, "Liquidity adjustment rất lớn.", "liquidity_bps"))
    if market.source_kind is SourceKind.SYNTHETIC:
        findings.append(DataQualityFinding("SYNTHETIC_DATA", Severity.MEDIUM, "Dữ liệu synthetic chỉ dùng học tập; không phải executable quote.", "source_kind"))
    elif market.source_kind in {SourceKind.OFFICIAL, SourceKind.PUBLIC}:
        findings.append(DataQualityFinding("REFERENCE_NOT_EXECUTABLE", Severity.MEDIUM, "Nguồn reference/context không được coi là executable bid/ask.", "source_kind"))
    if contract.maturity_date <= contract.value_date:
        findings.append(DataQualityFinding("NON_POSITIVE_TENOR", Severity.CRITICAL, "Maturity phải sau value date.", "maturity_date"))
    return tuple(findings)


def quality_status(findings: tuple[DataQualityFinding, ...]) -> str:
    severities = {finding.severity for finding in findings}
    if Severity.CRITICAL in severities or Severity.HIGH in severities:
        return "FAIL"
    if findings:
        return "WARN"
    return "PASS"

