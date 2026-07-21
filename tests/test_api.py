from __future__ import annotations

from io import BytesIO
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.database import SessionLocal
from app.db_models import DecisionRecord
from app.main import app


def test_health_and_dashboard():
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["pricing_available"] is True
        dashboard = client.get("/api/v1/dashboard")
        assert dashboard.status_code == 200
        payload = dashboard.json()
        assert payload["mode"] == "SIMULATION"
        assert payload["summary"]["decision"]["trade_ready"] is False
        serialized = dashboard.text.upper()
        assert "BUY" not in serialized
        assert "SELL" not in serialized


def test_unknown_pair_is_not_selected():
    with TestClient(app) as client:
        response = client.get("/api/v1/dashboard", params={"pair": "ABC/XYZ"})
        assert response.status_code == 200
        assert response.json()["selected_pair"] == "USD/VND"


def test_unvalidated_convention_is_pricing_locked():
    with TestClient(app) as client:
        dashboard = client.get("/api/v1/dashboard").json()["summary"]
        convention = {**dashboard["contract"]["convention"], "validated": False}
        response = client.post(
            "/api/v1/valuation/fx-forward",
            json={
                "convention": convention,
                "contract": dashboard["contract"],
                "market": dashboard["market"],
                "costs": {},
            },
        )
        assert response.status_code == 423
        assert response.json()["detail"]["code"] == "CONVENTION_UNVALIDATED"


def test_reverse_stress_and_portfolio_limit_api():
    with TestClient(app) as client:
        dashboard = client.get("/api/v1/dashboard").json()["summary"]
        valuation_payload = {
            "convention": dashboard["contract"]["convention"],
            "contract": dashboard["contract"],
            "market": dashboard["market"],
            "costs": {},
        }
        reverse = client.post(
            "/api/v1/risk/reverse-stress",
            json={**valuation_payload, "loss_limit_quote": "50000000"},
        )
        assert reverse.status_code == 200
        assert reverse.json()["adverse_direction"] == "SPOT_DOWN"

        portfolio = client.post(
            "/api/v1/risk/portfolio",
            json={
                "positions": [
                    {
                        "pair": "USD/VND",
                        "base_currency": "USD",
                        "quote_currency": "VND",
                        "direction": "LONG_BASE",
                        "notional_base": "100000",
                        "spot": "25000",
                        "counterparty": "Bank A",
                        "venue": "OTC-HANOI",
                        "tenor": "3M",
                        "settlement_type": "NDF",
                        "worst_stress_loss_quote": "10000000",
                    }
                ],
                "max_conservative_stress_loss_quote": "9000000",
                "max_counterparty_concentration_quote": "3000000000",
            },
        )
        assert portfolio.status_code == 200
        result = portfolio.json()
        assert result["status"] == "FAIL"
        assert result["diversification_credit_applied"] is False
        assert result["venue_concentration"]["OTC-HANOI"] == "2500000000"


def test_decision_pdf_export_is_readable():
    decision_id = None
    try:
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/decisions",
                json={
                    "instrument": "USD/VND",
                    "status": "WARN",
                    "thesis": "Executable edge cần được xác nhận bằng nguồn broker.",
                    "invalidation_condition": "Dữ liệu stale hoặc risk limit breach.",
                    "horizon": "3M",
                    "target_rate": "25124.07",
                    "stop_rate": "25080",
                    "snapshot": {
                        "market": {
                            "pair": "USD/VND",
                            "tenor": "3M",
                            "source_name": "Unit test",
                            "source_kind": "SYNTHETIC",
                            "observed_at": "2026-07-20T12:00:00Z",
                            "expires_at": "2026-07-20T12:30:00Z",
                        }
                    },
                    "result": {
                        "valuation": {
                            "fair_forward": "25124.07",
                            "fair_value_low": "25110",
                            "fair_value_high": "25138",
                            "present_value_quote": "1000000",
                            "settlement_currency": "VND",
                            "opportunity": {"executable_edge_bps": "8", "market_entry": "25080", "breakeven_rate": "25100"},
                            "sensitivities": {},
                        },
                        "decision": {
                            "opportunity_status": "WARN",
                            "risk_status": "PASS",
                            "evidence_status": "WARN",
                            "reasons": ["Synthetic data không phải executable quote."],
                        },
                    },
                    "model_version": "aegis-fx-0.1.0",
                    "notes": "PDF endpoint test",
                },
            )
            assert created.status_code == 201
            decision_id = created.json()["id"]
            response = client.get(f"/api/v1/reports/{decision_id}.pdf")
            assert response.status_code == 200
            assert response.headers["content-type"] == "application/pdf"
            assert response.content.startswith(b"%PDF")
            reader = PdfReader(BytesIO(response.content))
            assert len(reader.pages) >= 1
            assert "AEGIS DECISION EVIDENCE" in (reader.pages[0].extract_text() or "")
            outcome = client.post(
                f"/api/v1/decisions/{decision_id}/outcome",
                json={"outcome_rate": "25124.07", "outcome_pnl": "900000", "notes": "PDF endpoint test"},
            )
            assert outcome.status_code == 200
            analytics = client.get("/api/v1/decisions/analytics")
            assert analytics.status_code == 200
            assert analytics.json()["completed_cases"] >= 1
            assert analytics.json()["availability"] == "AVAILABLE"
    finally:
        if decision_id:
            with SessionLocal() as db:
                record = db.get(DecisionRecord, decision_id)
                if record:
                    db.delete(record)
                    db.commit()


def test_governed_market_snapshot_becomes_active_live_data():
    now = datetime.now(timezone.utc)
    observed = (now - timedelta(minutes=1)).isoformat().replace("+00:00", "Z")
    ingested = now.isoformat().replace("+00:00", "Z")
    expires = (now + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
    csv_payload = (
        "pair,tenor,settlement_type,spot_bid,spot_ask,forward_bid,forward_ask,base_discount_factor,quote_discount_factor,basis_bps,liquidity_bps,dispersion_bps,direction,source_kind,source_name,observed_at,effective_at,ingested_at,expires_at\n"
        f"USD/VND,3M,NDF,24990,25010,25060,25080,0.99255583,0.98765432,0,2.5,4,LONG_BASE,BROKER,Verified test broker,{observed},{observed},{ingested},{expires}\n"
    )
    with TestClient(app) as client:
        imported = client.post("/api/v1/market-data/imports", files={"file": ("broker.csv", csv_payload, "text/csv")})
        assert imported.status_code == 201
        snapshot = imported.json()["snapshot"]
        assert snapshot["status"] == "STAGED"
        assert snapshot["mode"] == "LIVE"
        approved = client.post(f"/api/v1/market-data/snapshots/{snapshot['id']}/approve", json={"actor": "data-owner"})
        assert approved.status_code == 200
        activated = client.post(f"/api/v1/market-data/snapshots/{snapshot['id']}/activate", json={"actor": "risk-owner"})
        assert activated.status_code == 200
        dashboard = client.get("/api/v1/dashboard").json()
        assert dashboard["mode"] == "LIVE"
        assert dashboard["active_snapshot"]["id"] == snapshot["id"]
        assert dashboard["summary"]["market"]["source_kind"] == "BROKER"


def test_sizing_governance_models_events_and_alerts():
    with TestClient(app) as client:
        sizing = client.post("/api/v1/decision-support/sizing", json={
            "current_notional": "100000", "account_equity_quote": "2000000000",
            "entry_rate": "25080", "stop_rate": "24880", "risk_budget_pct": "1",
            "worst_stress_loss_quote": "120000000", "max_stress_pct": "5",
        })
        assert sizing.status_code == 200
        assert sizing.json()["binding_constraint"] in {"STOP_LOSS_BUDGET", "STRESS_LOSS"}
        assert len(sizing.json()["counterfactuals"]) == 3

        expires = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
        requested = client.post("/api/v1/risk/overrides", json={
            "instrument": "USD/VND", "limit_name": "stress-loss", "reason": "Documented temporary exception for test",
            "owner": "requester", "expires_at": expires,
        })
        assert requested.status_code == 201
        rejected_self_review = client.post(f"/api/v1/risk/overrides/{requested.json()['id']}/review", json={"approver": "requester", "status": "APPROVED"})
        assert rejected_self_review.status_code == 409
        approved = client.post(f"/api/v1/risk/overrides/{requested.json()['id']}/review", json={"approver": "independent-reviewer", "status": "APPROVED"})
        assert approved.status_code == 200

        models = client.get("/api/v1/models")
        assert models.status_code == 200
        assert any(item["id"] == "aegis-fx-forward" for item in models.json())

        event = client.post("/api/v1/context/events", json={
            "source": "SBV", "title": "Official FX policy review", "currencies": ["USD", "VND"],
            "event_type": "POLICY", "starts_at": (datetime.now(timezone.utc) + timedelta(hours=4)).isoformat(),
            "materiality": "HIGH",
        })
        assert event.status_code == 201
        alerts = client.get("/api/v1/alerts").json()["alerts"]
        assert any(item["code"] == "OFFICIAL_EVENT_AHEAD" for item in alerts)
