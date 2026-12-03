"""Scrap cuaca Open-Meteo (harian dan per jam) untuk periode yang dipilih pengguna.

Contoh:
  python scrap_cuaca.py                                  (ditanya mulai dan akhir)
  python scrap_cuaca.py --mulai 2024-09-01 --akhir 2026-08-31
  python scrap_cuaca.py --mulai 2025-01-01 --sampai-hari-ini
Keluaran:
  hasil/cuaca_baru/cuaca/weather_data.csv         (harian)
  hasil/cuaca_baru/cuaca/weather_hourly_raw.csv   (per jam)
Keluaran ada di hasil/cuaca_baru/; unggah sendiri ke repo data bila ingin dipakai.
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import requests

# Lokasi kafe
LATITUDE, LONGITUDE, ELEVATION = -6.11185, 106.11000, 100
TIMEZONE = "Asia/Jakarta"
URL_ARSIP = "https://archive-api.open-meteo.com/v1/archive"
URL_PRAKIRAAN = "https://api.open-meteo.com/v1/forecast"   # dipakai untuk hari terbaru (arsip tertunda beberapa hari)
LAG_ARSIP_HARI = 5                                          # data arsip tersedia sampai kira-kira hari ini - 5

DAILY = ["precipitation_sum", "relative_humidity_2m_mean", "sunshine_duration",
         "temperature_2m_max", "temperature_2m_min", "temperature_2m_mean"]
HOURLY = ["precipitation", "relative_humidity_2m", "sunshine_duration", "temperature_2m"]




def tanya_tanggal(label: str, default: date | None = None) -> date:
    while True:
        teks = input(f"{label} (YYYY-MM-DD){' [Enter = hari ini]' if default else ''}: ").strip()
        if not teks and default:
            return default
        try:
            return datetime.strptime(teks, "%Y-%m-%d").date()
        except ValueError:
            print("  Format salah. Contoh: 2026-01-31")


def panggil(url: str, mulai: date, akhir: date, **jenis) -> dict:
    params = {"latitude": LATITUDE, "longitude": LONGITUDE, "elevation": ELEVATION,
              "start_date": mulai.isoformat(), "end_date": akhir.isoformat(), "timezone": TIMEZONE, **jenis}
    r = requests.get(url, params=params, timeout=60)
    r.raise_for_status()
    return r.json()


def ambil(jenis: str, variabel: list[str], mulai: date, akhir: date) -> dict:
    """Ambil data; bagian terbaru (lebih baru dari hari ini - LAG) dari API prakiraan, sisanya dari arsip."""
    batas = date.today() - timedelta(days=LAG_ARSIP_HARI)
    potongan = []
    if mulai <= batas:
        print(f"  arsip      : {mulai} s/d {min(akhir, batas)}")
        potongan.append(panggil(URL_ARSIP, mulai, min(akhir, batas), **{jenis: variabel})[jenis])
    if akhir > batas:
        m2 = max(mulai, batas + timedelta(days=1))
        print(f"  terbaru    : {m2} s/d {akhir} (API prakiraan, data hari berjalan bisa belum lengkap)")
        potongan.append(panggil(URL_PRAKIRAAN, m2, akhir, **{jenis: variabel})[jenis])
    gabung = {k: [] for k in potongan[0]}
    for p in potongan:
        for k in gabung:
            gabung[k] += p[k]
    return gabung


def jam(s):  # detik -> jam
    return None if s is None else s / 3600


def main() -> int:
    ap = argparse.ArgumentParser(description="Scrap cuaca Open-Meteo untuk periode bebas")
    ap.add_argument("--mulai", help="YYYY-MM-DD")
    ap.add_argument("--akhir", help="YYYY-MM-DD")
    ap.add_argument("--sampai-hari-ini", action="store_true", help="akhir periode = hari ini")
    a = ap.parse_args()

    hari_ini = date.today()
    mulai = datetime.strptime(a.mulai, "%Y-%m-%d").date() if a.mulai else tanya_tanggal("Tanggal mulai")
    if a.sampai_hari_ini:
        akhir = hari_ini
    elif a.akhir:
        akhir = datetime.strptime(a.akhir, "%Y-%m-%d").date()
    else:
        akhir = tanya_tanggal("Tanggal akhir", default=hari_ini)
    if akhir > hari_ini:
        print(f"Tanggal akhir {akhir} melewati hari ini; dipotong menjadi {hari_ini}.")
        akhir = hari_ini
    if mulai > akhir:
        print("[GAGAL] Tanggal mulai setelah tanggal akhir."); return 1

    out = (Path(__file__).resolve().parents[1] / "hasil" / "cuaca_baru") / "cuaca"
    out.mkdir(parents=True, exist_ok=True)
    print(f"Periode: {mulai} s/d {akhir}\nSimpan ke: {out}")

    print("\n[1/2] Cuaca harian")
    d = ambil("daily", DAILY, mulai, akhir)
    harian = pd.DataFrame({
        "date": pd.to_datetime(d["time"]), "rainfall": d["precipitation_sum"], "hum_avg": d["relative_humidity_2m_mean"],
        "sunshine": [jam(s) for s in d["sunshine_duration"]], "temp_max": d["temperature_2m_max"],
        "temp_min": d["temperature_2m_min"], "temp_avg": d["temperature_2m_mean"],
    }).dropna(subset=["rainfall", "hum_avg", "temp_avg"], how="all")
    harian.to_csv(out / "weather_data.csv", index=False)
    print(f"  {len(harian)} hari -> weather_data.csv | kosong: {int(harian.isnull().sum().sum())} sel")

    print("\n[2/2] Cuaca per jam")
    h = ambil("hourly", HOURLY, mulai, akhir)
    perjam = pd.DataFrame({
        "datetime": pd.to_datetime(h["time"]), "rainfall": h["precipitation"], "hum": h["relative_humidity_2m"],
        "sunshine": [jam(s) for s in h["sunshine_duration"]], "temp": h["temperature_2m"],
    }).dropna(subset=["rainfall", "hum", "temp"], how="all")
    perjam.to_csv(out / "weather_hourly_raw.csv", index=False)
    print(f"  {len(perjam)} jam -> weather_hourly_raw.csv")
    print("\n[OK] Selesai.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except requests.RequestException as e:
        print(f"[GAGAL] Tidak dapat mengambil data dari Open-Meteo: {e}")
        sys.exit(1)
