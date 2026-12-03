"""Cuaca harian dari Open-Meteo. Gagal jaringan -> None (fallback), ditandai di dashboard."""
from __future__ import annotations

import pandas as pd

from lib import config

URL = "https://api.open-meteo.com/v1/forecast"


def _cond(code, rain: float) -> str:
    """Kategori cuaca Dim_Weather: Cerah, Berawan, Hujan Ringan, Hujan Lebat."""
    if rain >= 20 or (code is not None and code in (65, 67, 75, 82, 95, 96, 99)):
        return "Hujan Lebat"
    if rain >= 1 or (code is not None and code in (51, 53, 55, 56, 57, 61, 63, 66, 80, 81)):
        return "Hujan Ringan"
    if code is not None and code in (2, 3, 45, 48):
        return "Berawan"
    return "Cerah"


def fetch(past_days: int = 1) -> dict | None:
    """Kembalikan {date: {temp, rain, cond}} untuk kemarin, hari ini, besok; None jika API gagal."""
    try:
        import requests
        r = requests.get(URL, params={"latitude": config.WEATHER_LAT, "longitude": config.WEATHER_LON,
                                      "daily": "temperature_2m_mean,precipitation_sum,weather_code",
                                      "timezone": "Asia/Jakarta", "past_days": past_days, "forecast_days": 3}, timeout=10)
        r.raise_for_status()
        d = r.json()["daily"]
        out = {}
        for i, t in enumerate(d["time"]):
            rain = float(d["precipitation_sum"][i] or 0)
            out[pd.Timestamp(t)] = {"temp": float(d["temperature_2m_mean"][i]), "rain": rain, "cond": _cond(d["weather_code"][i], rain)}
        return out
    except Exception:
        return None
