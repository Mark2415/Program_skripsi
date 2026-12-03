
from __future__ import annotations

import os
from pathlib import Path

from lib.paths import (  # noqa: F401  (jalur dipusatkan di lib/paths.py)
    ROOT, BASE_DIR, DB_PATH, OUT_DIR, RUNTIME_DIR, UPLOAD_DIR, LIVE_FORECAST, LIVE_META,
)

NON_MENU_CATEGORIES = ("Kolam Renang",)          # tiket renang bukan menu kafe
DOW_ID = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
TIER_AB_MODELS = ["Naive", "Seasonal Naive", "SARIMA", "Ridge", "Random Forest", "Gradient Boosting"]
TIER_C_MODELS = ["Naive", "Seasonal Naive", "SBA", "Mean28"]
CACHE_TTL = 3600                                  # detik
MIN_TRAIN_DAYS, MIN_HISTORY_DAYS = 60, 14
TIER_A_MIN_QTY, TIER_B_MIN_QTY = 1000, 200
PROMO_MIN_PCT = 0.01
LAGS, ROLLS = [1, 7, 14, 28], [7, 14, 28]
RIDGE_ALPHA = 300
WEATHER_LAT, WEATHER_LON = -6.11185, 106.11
WEATHER_CATEGORIES = ["Cerah", "Berawan", "Hujan Ringan", "Hujan Lebat"]
COLORS = {"actual": "#1e293b", "backtest": "#2563eb", "forecast": "#dc2626",
          "accent": "#0f766e", "muted": "#cbd5e1"}
