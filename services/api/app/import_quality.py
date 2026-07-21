from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable

import numpy as np
import pandas as pd

from aegis_domain.models import SourceKind


REQUIRED_IMPORT_COLUMNS = {
    "pair",
    "tenor",
    "spot_bid",
    "spot_ask",
    "forward_bid",
    "forward_ask",
    "source_kind",
    "observed_at",
}
SEVERITY_ORDER = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}


def _timestamp(value: Any) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timezone is required")
    return parsed.astimezone(timezone.utc)


def validate_import_frame(
    frame: pd.DataFrame,
    *,
    known_pairs: Iterable[str],
    now: datetime | None = None,
) -> tuple[int, list[dict[str, Any]]]:
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    known = {pair.upper() for pair in known_pairs}
    row_findings: dict[int, dict[str, str]] = {int(index): {} for index in frame.index}

    def add(index: int, code: str, severity: str) -> None:
        current = row_findings[int(index)].get(code)
        if current is None or SEVERITY_ORDER[severity] > SEVERITY_ORDER[current]:
            row_findings[int(index)][code] = severity

    duplicate_mask = frame.duplicated(subset=["pair", "tenor", "observed_at"], keep=False)
    for index in frame.index[duplicate_mask]:
        add(int(index), "DUPLICATE_OBSERVATION", "HIGH")

    numeric_columns = ["spot_bid", "spot_ask", "forward_bid", "forward_ask"]
    numeric = frame[numeric_columns].apply(pd.to_numeric, errors="coerce")
    mids = (numeric["forward_bid"] + numeric["forward_ask"]) / 2

    for index, row in frame.iterrows():
        index = int(index)
        if any(pd.isna(row[column]) or str(row[column]).strip() == "" for column in REQUIRED_IMPORT_COLUMNS):
            add(index, "MISSING_VALUE", "CRITICAL")
        pair = str(row.get("pair", "")).upper().strip()
        parts = pair.split("/")
        if len(parts) != 2 or any(len(item) != 3 or not item.isalpha() for item in parts) or parts[0] == parts[1]:
            add(index, "QUOTATION_FORMAT_INVALID", "CRITICAL")
        elif pair not in known:
            add(index, "CONVENTION_UNKNOWN", "CRITICAL")
        values = numeric.loc[index]
        if values.isna().any():
            add(index, "TYPE_INVALID", "CRITICAL")
        else:
            spot_bid, spot_ask, forward_bid, forward_ask = (float(values[column]) for column in numeric_columns)
            if min(spot_bid, spot_ask, forward_bid, forward_ask) <= 0:
                add(index, "NON_POSITIVE_QUOTE", "CRITICAL")
            if spot_bid > spot_ask:
                add(index, "SPOT_CROSSED", "CRITICAL")
            if forward_bid > forward_ask:
                add(index, "FORWARD_CROSSED", "CRITICAL")
            if spot_bid > 0 and (spot_ask - spot_bid) / spot_bid > 0.05:
                add(index, "SPOT_SCALE_OR_SPREAD_OUTLIER", "HIGH")
            if forward_bid > 0 and (forward_ask - forward_bid) / forward_bid > 0.05:
                add(index, "FORWARD_SCALE_OR_SPREAD_OUTLIER", "HIGH")
        source = str(row.get("source_kind", "")).upper()
        if source not in {item.value for item in SourceKind}:
            add(index, "SOURCE_KIND_INVALID", "CRITICAL")
        elif source == SourceKind.SYNTHETIC.value:
            add(index, "SIMULATION_ONLY", "MEDIUM")
        elif source in {SourceKind.OFFICIAL.value, SourceKind.PUBLIC.value}:
            add(index, "REFERENCE_NOT_EXECUTABLE", "MEDIUM")
        try:
            observed = _timestamp(row["observed_at"])
            if observed > now:
                add(index, "FUTURE_TIMESTAMP", "HIGH")
            parsed_optional: dict[str, datetime] = {}
            for column in ("effective_at", "ingested_at", "expires_at"):
                if column in frame.columns and not pd.isna(row.get(column)):
                    parsed_optional[column] = _timestamp(row[column])
            if parsed_optional.get("ingested_at") and parsed_optional["ingested_at"] < observed:
                add(index, "INGESTION_ORDER", "HIGH")
            if parsed_optional.get("effective_at") and parsed_optional.get("expires_at") and parsed_optional["effective_at"] > parsed_optional["expires_at"]:
                add(index, "EFFECTIVE_AFTER_EXPIRY", "HIGH")
            if parsed_optional.get("expires_at") and parsed_optional["expires_at"] <= now:
                add(index, "STALE_DATA", "CRITICAL")
            if parsed_optional.get("ingested_at") and (parsed_optional["ingested_at"] - observed).total_seconds() > 86400:
                add(index, "HISTORICAL_BACKFILL", "MEDIUM")
        except (TypeError, ValueError, OverflowError):
            add(index, "TIMESTAMP_INVALID", "CRITICAL")

        if {"value_date", "maturity_date"}.issubset(frame.columns) and not pd.isna(row.get("value_date")) and not pd.isna(row.get("maturity_date")):
            try:
                value_date = datetime.fromisoformat(str(row["value_date"])).date()
                maturity_date = datetime.fromisoformat(str(row["maturity_date"])).date()
                days = (maturity_date - value_date).days
                expected = {"1M": (20, 45), "3M": (70, 110), "6M": (150, 220), "12M": (300, 430)}.get(str(row["tenor"]).upper())
                if days <= 0 or (expected and not expected[0] <= days <= expected[1]):
                    add(index, "TENOR_DATE_MISMATCH", "HIGH")
            except ValueError:
                add(index, "CONTRACT_DATE_INVALID", "CRITICAL")

    grouping = frame.assign(_mid=mids).groupby(["pair", "tenor"], dropna=False)
    for _, group in grouping:
        finite = group[np.isfinite(group["_mid"].astype(float, errors="ignore"))] if len(group) else group
        if len(finite) >= 3:
            median = float(finite["_mid"].median())
            if median:
                for index, value in finite["_mid"].items():
                    if abs(float(value) / median - 1) > 0.10:
                        add(int(index), "CROSS_SECTION_OUTLIER", "HIGH")
        if len(finite) >= 2:
            low = float(finite["_mid"].min())
            high = float(finite["_mid"].max())
            midpoint = (low + high) / 2
            dispersion_bps = (high - low) / midpoint * 10000 if midpoint > 0 else 0
            if dispersion_bps >= 25:
                severity = "CRITICAL" if dispersion_bps >= 100 else "HIGH"
                for index in finite.index:
                    add(int(index), "CROSS_SOURCE_DISAGREEMENT", severity)

    findings: list[dict[str, Any]] = []
    rejected = 0
    for index in frame.index:
        codes = row_findings[int(index)]
        if not codes:
            continue
        severity = max(codes.values(), key=lambda item: SEVERITY_ORDER[item])
        if SEVERITY_ORDER[severity] >= SEVERITY_ORDER["HIGH"]:
            rejected += 1
        findings.append({"row": int(index) + 2, "severity": severity, "codes": sorted(codes)})
    return len(frame) - rejected, findings
