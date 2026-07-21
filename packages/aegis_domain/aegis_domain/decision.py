from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from .models import (
    DataQualityFinding,
    DecisionStatus,
    Severity,
    SourceKind,
    ValuationResult,
    decimal,
    jsonable,
)


@dataclass(frozen=True, slots=True)
class DecisionPolicy:
    min_executable_edge_bps: Decimal = Decimal("5")
    warn_edge_bps: Decimal = Decimal("10")
    max_risk_per_trade_pct: Decimal = Decimal("1")
    max_worst_stress_loss_pct: Decimal = Decimal("3")
    min_reward_risk: Decimal = Decimal("2")
    max_counterparty_exposure_pct: Decimal = Decimal("15")

    def __post_init__(self) -> None:
        for name in (
            "min_executable_edge_bps",
            "warn_edge_bps",
            "max_risk_per_trade_pct",
            "max_worst_stress_loss_pct",
            "min_reward_risk",
            "max_counterparty_exposure_pct",
        ):
            object.__setattr__(self, name, decimal(getattr(self, name)))


@dataclass(frozen=True, slots=True)
class DecisionEvaluation:
    status: DecisionStatus
    opportunity_status: DecisionStatus
    risk_status: DecisionStatus
    evidence_status: DecisionStatus
    reasons: tuple[str, ...]
    limit_checks: dict[str, dict[str, str | bool]]
    trade_ready: bool

    def to_dict(self) -> dict:
        return jsonable(self)


def _limit_check(value: Decimal, limit: Decimal, operator: str) -> dict[str, str | bool]:
    passed = value <= limit if operator == "<=" else value >= limit
    return {"value": str(value), "limit": str(limit), "operator": operator, "passed": passed}


def evaluate_decision(
    valuation: ValuationResult,
    findings: Iterable[DataQualityFinding],
    *,
    source_kind: SourceKind,
    policy: DecisionPolicy | None = None,
    risk_per_trade_pct: Decimal | str | float = Decimal("0"),
    worst_stress_loss_pct: Decimal | str | float = Decimal("0"),
    reward_risk: Decimal | str | float = Decimal("0"),
    counterparty_exposure_pct: Decimal | str | float = Decimal("0"),
    official_event_imminent: bool = False,
) -> DecisionEvaluation:
    policy = policy or DecisionPolicy()
    risk_per_trade = decimal(risk_per_trade_pct)
    worst_stress = decimal(worst_stress_loss_pct)
    rr = decimal(reward_risk)
    counterparty = decimal(counterparty_exposure_pct)
    checks = {
        "risk_per_trade_pct": _limit_check(risk_per_trade, policy.max_risk_per_trade_pct, "<="),
        "worst_stress_loss_pct": _limit_check(worst_stress, policy.max_worst_stress_loss_pct, "<="),
        "reward_risk": _limit_check(rr, policy.min_reward_risk, ">="),
        "counterparty_exposure_pct": _limit_check(counterparty, policy.max_counterparty_exposure_pct, "<="),
    }
    findings = tuple(findings)
    severe = [finding for finding in findings if finding.severity in {Severity.CRITICAL, Severity.HIGH}]
    warnings = [finding for finding in findings if finding.severity in {Severity.MEDIUM, Severity.LOW}]
    edge = valuation.opportunity.executable_edge_bps
    reasons: list[str] = []

    opportunity_status = DecisionStatus.PASS
    if edge <= Decimal("0"):
        opportunity_status = DecisionStatus.FAIL
        reasons.append("Executable edge sau toàn bộ chi phí không dương.")
    elif edge < policy.min_executable_edge_bps:
        opportunity_status = DecisionStatus.WARN
        reasons.append("Executable edge dương nhưng chưa vượt minimum threshold.")
    elif edge < policy.warn_edge_bps:
        opportunity_status = DecisionStatus.WARN
        reasons.append("Executable edge chỉ có headroom nhỏ so với threshold.")

    risk_status = DecisionStatus.PASS
    failed_limits = [name for name, check in checks.items() if not bool(check["passed"])]
    if failed_limits:
        risk_status = DecisionStatus.FAIL
        reasons.append("Risk limit breach: " + ", ".join(failed_limits) + ".")

    evidence_status = DecisionStatus.PASS
    if severe:
        evidence_status = DecisionStatus.FAIL
        reasons.extend(f"{finding.code}: {finding.message}" for finding in severe)
    elif warnings or source_kind in {SourceKind.SYNTHETIC, SourceKind.OFFICIAL, SourceKind.PUBLIC}:
        evidence_status = DecisionStatus.WARN
        reasons.extend(f"{finding.code}: {finding.message}" for finding in warnings)
    if official_event_imminent:
        evidence_status = DecisionStatus.WARN if evidence_status is DecisionStatus.PASS else evidence_status
        reasons.append("Có official macro event sắp diễn ra; kết quả bị hạ xuống WARN.")

    statuses = {opportunity_status, risk_status, evidence_status}
    if DecisionStatus.FAIL in statuses:
        status = DecisionStatus.FAIL
    elif DecisionStatus.WARN in statuses:
        status = DecisionStatus.WARN
    else:
        status = DecisionStatus.PASS
    trade_ready = status is DecisionStatus.PASS and source_kind in {SourceKind.BROKER, SourceKind.USER}
    if not reasons:
        reasons.append("Opportunity, risk limits và evidence quality đều đạt policy.")
    return DecisionEvaluation(
        status=status,
        opportunity_status=opportunity_status,
        risk_status=risk_status,
        evidence_status=evidence_status,
        reasons=tuple(reasons),
        limit_checks=checks,
        trade_ready=trade_ready,
    )

