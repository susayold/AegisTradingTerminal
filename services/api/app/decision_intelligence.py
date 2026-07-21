from __future__ import annotations

from decimal import Decimal, DivisionByZero
from typing import Any


ZERO = Decimal("0")


def calculate_position_sizing(
    *,
    current_notional: Decimal,
    account_equity_quote: Decimal,
    entry_rate: Decimal,
    stop_rate: Decimal,
    risk_budget_pct: Decimal,
    worst_stress_loss_quote: Decimal = ZERO,
    max_stress_pct: Decimal = Decimal("5"),
    current_counterparty_exposure_quote: Decimal = ZERO,
    max_counterparty_exposure_quote: Decimal | None = None,
) -> dict[str, Any]:
    risk_budget_quote = account_equity_quote * risk_budget_pct / Decimal("100")
    stop_distance = abs(entry_rate - stop_rate)
    stop_limited = risk_budget_quote / stop_distance if stop_distance else ZERO
    constraints: list[dict[str, str]] = [
        {"name": "STOP_LOSS_BUDGET", "max_notional": str(stop_limited), "headroom_quote": str(risk_budget_quote)},
    ]
    if worst_stress_loss_quote > ZERO:
        max_stress_quote = account_equity_quote * max_stress_pct / Decimal("100")
        stress_limited = current_notional * max_stress_quote / worst_stress_loss_quote
        constraints.append({"name": "STRESS_LOSS", "max_notional": str(stress_limited), "headroom_quote": str(max_stress_quote - worst_stress_loss_quote)})
    if max_counterparty_exposure_quote is not None:
        remaining = max(ZERO, max_counterparty_exposure_quote - current_counterparty_exposure_quote)
        counterparty_limited = remaining / entry_rate if entry_rate else ZERO
        constraints.append({"name": "COUNTERPARTY", "max_notional": str(counterparty_limited), "headroom_quote": str(remaining)})
    binding = min(constraints, key=lambda item: Decimal(item["max_notional"]))
    max_safe_notional = max(ZERO, Decimal(binding["max_notional"]))
    utilization = current_notional / max_safe_notional * Decimal("100") if max_safe_notional else Decimal("999")
    return {
        "current_notional": str(current_notional),
        "max_safe_notional": str(max_safe_notional),
        "recommended_notional": str(min(current_notional, max_safe_notional)),
        "binding_constraint": binding["name"],
        "utilization_pct": str(utilization),
        "status": "PASS" if utilization <= 80 else ("WARN" if utilization <= 100 else "FAIL"),
        "constraints": constraints,
        "counterfactuals": [
            {"change": "Tăng stop distance 25%", "max_safe_notional": str(max_safe_notional / Decimal("1.25"))},
            {"change": "Giảm risk budget 25%", "max_safe_notional": str(max_safe_notional * Decimal("0.75"))},
            {"change": "Giảm notional về mức an toàn", "notional": str(min(current_notional, max_safe_notional))},
        ],
    }


def build_decision_command(calc: Any, risk_intelligence: dict[str, Any], mode: str) -> dict[str, Any]:
    valuation = calc.valuation
    worst_loss = max((max(ZERO, -item.pnl_change_quote) for item in calc.scenarios), default=ZERO)
    sizing = calculate_position_sizing(
        current_notional=calc.contract.notional_base,
        account_equity_quote=max(calc.contract.account_equity_quote, Decimal("1")),
        entry_rate=valuation.opportunity.market_entry,
        stop_rate=valuation.opportunity.breakeven_rate,
        risk_budget_pct=Decimal("1"),
        worst_stress_loss_quote=worst_loss,
        max_stress_pct=Decimal("5"),
    )
    failed = [item for item in risk_intelligence.get("risk_cases", []) if item.get("status") == "FAIL"]
    warned = [item for item in risk_intelligence.get("risk_cases", []) if item.get("status") == "WARN"]
    reasons = list(calc.decision.reasons)
    if mode == "SIMULATION":
        top_blocker = "Dữ liệu SIMULATION không thể tạo trade-ready PASS"
        next_action = "Import executable broker/user quote, duyệt và kích hoạt snapshot"
    elif failed:
        top_blocker = str(failed[0].get("title") or failed[0].get("name") or "Risk limit breach")
        next_action = "Giảm notional hoặc xử lý limit breach trước khi lưu quyết định"
    elif warned:
        top_blocker = str(warned[0].get("title") or warned[0].get("name") or "Risk warning")
        next_action = "Xác minh dữ liệu và chạy stress bổ sung"
    else:
        top_blocker = reasons[0] if reasons else "Không có blocker trọng yếu"
        next_action = "Ghi nhận thesis, invalidation và lịch review trong Journal"
    evidence_penalty = 35 if mode == "SIMULATION" else 0
    evidence_penalty += min(30, len(calc.findings) * 8)
    confidence = max(0, min(100, 100 - evidence_penalty - len(failed) * 12 - len(warned) * 3))
    return {
        "status": calc.decision.status.value,
        "confidence": confidence,
        "max_safe_notional": sizing["max_safe_notional"],
        "sizing_status": sizing["status"],
        "binding_constraint": sizing["binding_constraint"],
        "top_blocker": top_blocker,
        "next_best_action": next_action,
        "what_changes_status": [
            "Executable edge sau toàn bộ chi phí phải dương và vượt threshold",
            "Snapshot phải ACTIVE, còn hạn và có source BROKER/USER",
            "Convention phải validated và không có CRITICAL data finding",
            "Mọi hard risk limit phải PASS; override không tự nâng status",
        ],
        "sizing": sizing,
    }
