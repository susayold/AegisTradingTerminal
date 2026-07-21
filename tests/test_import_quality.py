from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd

from app.import_quality import validate_import_frame


NOW = datetime(2026, 7, 20, 13, tzinfo=timezone.utc)


def _row(**changes):
    row = {
        "pair": "USD/VND",
        "tenor": "3M",
        "spot_bid": 24990,
        "spot_ask": 25010,
        "forward_bid": 25060,
        "forward_ask": 25080,
        "source_kind": "SYNTHETIC",
        "observed_at": "2026-07-20T12:00:00Z",
        "effective_at": "2026-07-20T12:00:00Z",
        "ingested_at": "2026-07-20T12:00:05Z",
        "expires_at": "2026-07-20T23:59:59Z",
    }
    row.update(changes)
    return row


def test_clean_synthetic_import_is_accepted_but_labeled():
    accepted, findings = validate_import_frame(pd.DataFrame([_row()]), known_pairs={"USD/VND"}, now=NOW)
    assert accepted == 1
    assert findings[0]["severity"] == "MEDIUM"
    assert "SIMULATION_ONLY" in findings[0]["codes"]


def test_duplicate_crossed_stale_and_unknown_convention_are_rejected():
    bad = _row(
        pair="ABC/XYZ",
        spot_bid=2,
        spot_ask=1,
        expires_at="2026-07-20T12:30:00Z",
        source_kind="BROKER",
    )
    accepted, findings = validate_import_frame(pd.DataFrame([bad, bad]), known_pairs={"USD/VND"}, now=NOW)
    assert accepted == 0
    codes = {code for finding in findings for code in finding["codes"]}
    assert {"DUPLICATE_OBSERVATION", "CONVENTION_UNKNOWN", "SPOT_CROSSED", "STALE_DATA"}.issubset(codes)


def test_timestamp_tenor_and_source_dispersion_checks():
    rows = [
        _row(observed_at="2026-07-20T12:00:00Z", source_kind="BROKER", value_date="2026-07-22", maturity_date="2026-07-25"),
        _row(observed_at="2026-07-20T12:01:00Z", source_kind="USER", forward_bid=26060, forward_ask=26080, value_date="2026-07-22", maturity_date="2026-10-20"),
        _row(observed_at="2026-07-20T14:00:00Z", ingested_at="2026-07-20T11:00:00Z", source_kind="PUBLIC", forward_bid=25061, forward_ask=25081, value_date="2026-07-22", maturity_date="2026-10-20"),
    ]
    accepted, findings = validate_import_frame(pd.DataFrame(rows), known_pairs={"USD/VND"}, now=NOW)
    assert accepted == 0
    codes = {code for finding in findings for code in finding["codes"]}
    assert "TENOR_DATE_MISMATCH" in codes
    assert "CROSS_SOURCE_DISAGREEMENT" in codes
    assert "FUTURE_TIMESTAMP" in codes
    assert "INGESTION_ORDER" in codes
    assert "REFERENCE_NOT_EXECUTABLE" in codes
