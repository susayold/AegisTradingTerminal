from __future__ import annotations

from decimal import Decimal

from fastapi.testclient import TestClient

from app.config import get_settings
from app.dashboard import build_dashboard
from app.main import app


def test_risk_intelligence_is_deep_and_auditable():
    intelligence = build_dashboard(get_settings())["risk_intelligence"]

    assert len(intelligence["kpis"]) >= 90
    assert len(intelligence["category_summary"]) >= 10
    assert len(intelligence["risk_cases"]) >= 25
    assert len(intelligence["trend"]) == 30
    assert len(intelligence["limit_utilization"]) >= 8
    assert intelligence["methodology"]["diversification"].startswith("No diversification")

    ids = [item["id"] for item in intelligence["kpis"]]
    assert len(ids) == len(set(ids))
    by_id = {item["id"]: item for item in intelligence["kpis"]}
    assert by_id["convention_coverage"]["value"] == "100"
    assert by_id["convention_coverage"]["status"] == "PASS"
    assert by_id["curve_coverage"]["status"] == "PASS"
    assert by_id["settlement_definition"]["value"] == "100"
    assert by_id["settlement_definition"]["status"] == "PASS"
    assert by_id["historical_observations"]["value"] == 520
    assert by_id["historical_observations"]["status"] == "PASS"
    for item in intelligence["kpis"]:
        assert item["formula"]
        assert item["description"]
        assert item["source"]
        assert item["scope"]
        assert item["status"] in {"PASS", "WARN", "FAIL", "UNAVAILABLE"}

    for item in intelligence["risk_cases"]:
        assert item["trigger"]
        assert item["impact"]
        assert item["action"]
        assert item["evidence"]
        assert item["status"] in {"ACTIVE", "WATCH", "CLEAR", "UNAVAILABLE"}


def test_risk_intelligence_exposes_market_and_liquidity_separately():
    scenarios = build_dashboard(get_settings())["risk_intelligence"]["scenario_matrix"]
    liquidity = next(item for item in scenarios if "Liquidity" in item["name"])

    assert Decimal(liquidity["liquidity_cost_quote"]) > 0
    assert Decimal(liquidity["pnl_change_quote"]) == (
        Decimal(liquidity["market_pnl_change_quote"]) - Decimal(liquidity["liquidity_cost_quote"])
    )


def test_risk_kpi_and_case_endpoints_support_pair_filter():
    with TestClient(app) as client:
        kpis = client.get("/api/v1/risk/kpis", params={"pair": "EUR/USD"})
        cases = client.get("/api/v1/risk/cases", params={"pair": "EUR/USD"})

    assert kpis.status_code == 200
    assert cases.status_code == 200
    assert kpis.json()["summary"]["total"] >= 90
    assert len(cases.json()["cases"]) >= 25
