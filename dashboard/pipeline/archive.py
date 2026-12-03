"""Arsip berkas penjualan unggahan (runtime/uploads): daftar, validasi ulang, simpan, hapus, dan penggabungan per tanggal.

Berkas arsip tidak mengubah data warehouse. Hanya berkas bertanggal setelah data terakhir di data warehouse
yang dipakai prediksi; sisanya dianggap sudah tercakup ETL.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pandas as pd
import streamlit as st

from lib import config
from . import validate

_STAMP = re.compile(r"^(\d{8})_(\d{6})_")


def display_name(p: Path) -> str:
    return _STAMP.sub("", p.name)


def stamp_of(p: Path) -> str:
    m = _STAMP.match(p.name)
    return pd.to_datetime(m.group(1) + m.group(2), format="%Y%m%d%H%M%S").strftime("%d-%m-%Y %H:%M") if m else \
        pd.Timestamp(p.stat().st_mtime, unit="s").strftime("%d-%m-%Y %H:%M")


def files() -> list[Path]:
    d = config.UPLOAD_DIR
    return sorted((p for p in d.glob("*.csv")), key=lambda p: p.stat().st_mtime) if d.exists() else []


@st.cache_data(show_spinner=False)
def _parse(path: str, mtime: float, known: tuple):
    raw = Path(path).read_bytes()
    try:
        return validate.parse_upload(raw, set(known))
    except Exception as e:                       # berkas rusak: laporkan, jangan hentikan halaman
        return None, validate.Report(errors=[f"berkas tidak terbaca ({type(e).__name__})"])


def entries(known: set[str]) -> list[dict]:
    """Setiap berkas arsip beserta hasil validasinya (urut dari yang terlama)."""
    kt, out = tuple(sorted(known)), []
    for p in files():
        x, rep = _parse(str(p), p.stat().st_mtime, kt)
        dates = sorted(rep.info.get("tanggal", [])) if rep.ok else []
        out.append({"path": p, "name": display_name(p), "saved": stamp_of(p), "size": p.stat().st_size, "x": x, "rep": rep, "dates": dates})
    return out


def is_new(e: dict, dw_end: pd.Timestamp) -> bool:
    """Berkas valid yang memuat minimal satu tanggal setelah data terakhir di data warehouse."""
    return bool(e["rep"].ok and e["dates"] and max(e["dates"]) > dw_end.date())


def save(name: str, raw: bytes) -> tuple[Path, bool]:
    """Simpan unggahan ke arsip. Bila isi sama persis sudah ada, tidak disimpan ulang. Mengembalikan (jalur, baru?)."""
    config.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha1(raw).hexdigest()
    for p in files():
        if p.stat().st_size == len(raw) and hashlib.sha1(p.read_bytes()).hexdigest() == h:
            return p, False
    safe = re.sub(r"[^\w.\- ]", "_", name)
    p = config.UPLOAD_DIR / f"{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}_{safe}"
    p.write_bytes(raw)
    return p, True


def delete(path: Path) -> None:
    p = Path(path).resolve()
    if p.parent != config.UPLOAD_DIR.resolve() or p.suffix.lower() != ".csv":     # hanya berkas di folder arsip
        raise ValueError("Jalur di luar folder arsip.")
    p.unlink(missing_ok=True)


def dedupe_by_date(frames: list[pd.DataFrame]) -> pd.DataFrame:
    """Gabungkan; bila satu tanggal ada di beberapa berkas, pakai berkas yang paling akhir dalam daftar."""
    seen: set = set()
    keep = []
    for x in reversed(frames):
        ds = set(x.date.unique())
        keep.append(x[~x.date.isin(seen)])
        seen |= ds
    return pd.concat(list(reversed(keep)), ignore_index=True)


def missing_dates(entries_new: list[dict], dw_end: pd.Timestamp, until: pd.Timestamp) -> list:
    """Tanggal setelah data terakhir sampai `until` yang tidak ada di arsip."""
    have = {d for e in entries_new for d in e["dates"]}
    return [d.date() for d in pd.date_range(dw_end + pd.Timedelta(days=1), until) if d.date() not in have]
