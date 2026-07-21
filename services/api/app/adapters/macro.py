from __future__ import annotations

from typing import Any

import httpx


async def new_york_fed_latest_rates() -> dict[str, Any]:
    url = "https://markets.newyorkfed.org/api/rates/all/latest.json"
    async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
        response = await client.get(url)
        response.raise_for_status()
        return {"source": "Federal Reserve Bank of New York", "url": url, "data": response.json()}


async def ecb_data(flow_ref: str, key: str, *, start_period: str | None = None) -> dict[str, Any]:
    url = f"https://data-api.ecb.europa.eu/service/data/{flow_ref}/{key}"
    params = {"format": "jsondata", "detail": "dataonly"}
    if start_period:
        params["startPeriod"] = start_period
    async with httpx.AsyncClient(timeout=12, follow_redirects=True) as client:
        response = await client.get(url, params=params)
        response.raise_for_status()
        return {"source": "ECB Data Portal", "url": str(response.url), "data": response.json()}


async def fred_series(series_id: str, api_key: str) -> dict[str, Any]:
    if not api_key:
        return {"available": False, "message": "FRED API key chưa được cấu hình."}
    url = "https://api.stlouisfed.org/fred/series/observations"
    params = {"series_id": series_id, "api_key": api_key, "file_type": "json"}
    async with httpx.AsyncClient(timeout=12, follow_redirects=True) as client:
        response = await client.get(url, params=params)
        response.raise_for_status()
        return {
            "available": True,
            "source": "FRED API",
            "notice": "This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.",
            "data": response.json(),
        }


def source_catalog() -> list[dict[str, str]]:
    return [
        {"source": "SBV", "role": "Central rate, policy and interbank reports", "control": "Reference/fixing context only", "url": "https://www.sbv.gov.vn/"},
        {"source": "ECB Data Portal", "role": "Official EUR macro and rates", "control": "Reference data", "url": "https://data.ecb.europa.eu/"},
        {"source": "New York Fed", "role": "SOFR and administered rates", "control": "Reference data", "url": "https://www.newyorkfed.org/markets/reference-rates/sofr"},
        {"source": "FRED", "role": "Optional macro series", "control": "Requires user API key", "url": "https://fred.stlouisfed.org/docs/api/fred/"},
        {"source": "GDELT", "role": "News discovery", "control": "Never a pricing source", "url": "https://www.gdeltproject.org/"},
    ]

