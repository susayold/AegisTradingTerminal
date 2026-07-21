from __future__ import annotations

import argparse
from pathlib import Path

from app.reports import build_decision_pdf


SAMPLE = {
    "id": "sample-evidence",
    "instrument": "USD/VND",
    "status": "WARN",
    "thesis": "Fair-value gap còn dương sau executable costs, nhưng cần quote broker được kiểm chứng.",
    "invalidation_condition": "Dữ liệu stale, fixing convention thay đổi hoặc worst stress loss vượt limit.",
    "horizon": "3M NDF",
    "target_rate": "25124.0695",
    "stop_rate": "25080.0000",
    "model_version": "aegis-fx-0.1.0",
    "created_at": "2026-07-20T12:00:00+00:00",
    "snapshot": {
        "market": {
            "pair": "USD/VND",
            "tenor": "3M",
            "source_name": "Aegis synthetic learning set",
            "source_kind": "SYNTHETIC",
            "observed_at": "2026-07-20T11:58:00+00:00",
            "expires_at": "2026-07-20T12:28:00+00:00",
        }
    },
    "result": {
        "valuation": {
            "fair_forward": "25124.0694719991",
            "fair_value_low": "25111.1972168531",
            "fair_value_high": "25136.9417271451",
            "present_value_quote": "4840194.76",
            "settlement_currency": "VND",
            "opportunity": {
                "executable_edge_bps": "11.5506",
                "market_entry": "25080",
                "breakeven_rate": "25109.0198",
            },
            "sensitivities": {
                "fx_delta_quote_per_spot_unit": "99255.583",
                "base_curve_pv01_quote": "-61184.19",
                "quote_curve_pv01_quote": "61052.52",
                "basis_pv01_quote": "61185.70",
            },
        },
        "decision": {
            "opportunity_status": "PASS",
            "risk_status": "PASS",
            "evidence_status": "WARN",
            "reasons": [
                "SYNTHETIC_DATA: dữ liệu chỉ dùng học tập, không phải executable quote.",
                "AI context không được thay đổi calculation hoặc decision status.",
            ],
        },
    },
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("output/pdf/aegis-decision-sample.pdf"))
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(build_decision_pdf(SAMPLE))
    print(args.output.resolve())


if __name__ == "__main__":
    main()
