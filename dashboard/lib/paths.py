"""Semua jalur dipusatkan di sini.

Susunan proyek: <proyek>/dashboard (aplikasi), <proyek>/database, <proyek>/hasil/analisis.
Variabel lingkungan opsional: CAFE_BASE_DIR, CAFE_DB_PATH, CAFE_OUT_DIR, CAFE_RUNTIME_DIR.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]                         # folder dashboard
BASE_DIR = Path(os.environ.get("CAFE_BASE_DIR", ROOT.parent))      # folder proyek

DB_PATH = Path(os.environ.get("CAFE_DB_PATH", BASE_DIR / "database" / "cafe.db"))
OUT_DIR = Path(os.environ.get("CAFE_OUT_DIR", BASE_DIR / "hasil" / "analisis"))

RUNTIME_DIR = Path(os.environ.get("CAFE_RUNTIME_DIR", ROOT / "runtime"))   # prediksi unggahan, cadangan akun
UPLOAD_DIR = Path(os.environ.get("CAFE_UPLOAD_DIR", str(Path.home() / "unggahan_kafe")))                                 # CSV mentah: di luar folder program
LIVE_FORECAST = RUNTIME_DIR / "forecast_d1_live.csv"
LIVE_META = RUNTIME_DIR / "forecast_d1_live.json"
