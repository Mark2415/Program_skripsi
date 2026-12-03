"""Filter global. Nilai disimpan di st.session_state agar konsisten antar halaman."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from . import config, data

ALL = "Semua"
DEFAULTS = {
    "f_range": None,
    "f_dow": list(config.DOW_ID),
    "f_week": ALL,
    "f_holiday": ALL,
    "f_ramadan": ALL,
    "f_weather": list(config.WEATHER_CATEGORIES),
    "f_member": ALL,
    "f_dtype": ["Aktual", "Backtest", "Forecast"],
}
LABELS = {"f_range": "Rentang tanggal", "f_dow": "Hari", "f_week": "Hari kerja / akhir pekan", "f_holiday": "Status libur",
          "f_ramadan": "Ramadan / Lebaran", "f_weather": "Kategori cuaca", "f_member": "Keanggotaan", "f_dtype": "Tipe data"}


def _sticky(name: str, default):
    """Pulihkan nilai tersimpan ke kunci widget sebelum widget dibuat."""
    wk = "w" + name
    if wk not in st.session_state:
        st.session_state[wk] = st.session_state.get(name, default)
    return wk


def _save(name: str, wk: str):
    st.session_state[name] = st.session_state[wk]


def get(name: str):
    return st.session_state.get(name, DEFAULTS[name])


def bar(show: list[str], bounds: tuple | None = None, expanded: bool = False) -> dict:
    """Tampilkan filter yang relevan untuk halaman. Mengembalikan dict nilai semua filter."""
    lo, hi = bounds if bounds else (None, None)
    with st.expander("Filter", expanded=expanded):
        specs = [n for n in DEFAULTS if n in show]
        for i in range(0, len(specs), 4):
            cols = st.columns(4)
            for c, name in zip(cols, specs[i:i + 4]):
                wk = _sticky(name, DEFAULTS[name] if name != "f_range" else (lo, hi))
                if name == "f_range":
                    c.date_input(LABELS[name], min_value=lo, max_value=hi, key=wk, on_change=_save, args=(name, wk))
                elif name == "f_dow":
                    c.multiselect(LABELS[name], config.DOW_ID, key=wk, on_change=_save, args=(name, wk))
                elif name == "f_week":
                    c.selectbox(LABELS[name], [ALL, "Hari kerja", "Akhir pekan"], key=wk, on_change=_save, args=(name, wk))
                elif name == "f_holiday":
                    c.selectbox(LABELS[name], [ALL, "Hari biasa", "Libur nasional / cuti bersama"], key=wk, on_change=_save, args=(name, wk))
                elif name == "f_ramadan":
                    c.selectbox(LABELS[name], [ALL, "Periode Ramadan", "H-3 s.d. H+3 Lebaran", "Di luar Ramadan dan Lebaran"],
                                key=wk, on_change=_save, args=(name, wk))
                elif name == "f_weather":
                    c.multiselect(LABELS[name], config.WEATHER_CATEGORIES, key=wk, on_change=_save, args=(name, wk))
                elif name == "f_member":
                    c.selectbox(LABELS[name], [ALL, "Member", "Non-member"], key=wk, on_change=_save, args=(name, wk))
                elif name == "f_dtype":
                    c.multiselect(LABELS[name], ["Aktual", "Backtest", "Forecast"], key=wk, on_change=_save, args=(name, wk))
                st.session_state[name] = st.session_state[wk]
        if st.button("Atur ulang filter", key="reset_filters"):
            for n in DEFAULTS:
                st.session_state.pop(n, None); st.session_state.pop("w" + n, None)
            st.rerun()
    vals = {n: (st.session_state.get(n, DEFAULTS[n]) if n in show else DEFAULTS[n]) for n in DEFAULTS}
    active = [LABELS[n] for n in show if n in DEFAULTS and vals[n] not in (DEFAULTS[n], None) and not (n == "f_range" and vals[n] == (lo, hi))]
    if active:
        st.caption("Filter aktif: " + ", ".join(active))
    return vals


def apply_daily(df: pd.DataFrame, f: dict) -> pd.DataFrame:
    """Terapkan filter ke tabel harian (kolom date, dow_name, is_weekend, is_holiday, is_joint_leave, is_ramadan, lebaran_window,
    actual_weather_cond bila ada). Filter keanggotaan mengganti Net Sales dan transaksi dengan nilai member / non-member."""
    out = df.copy()
    r = f.get("f_range")
    if isinstance(r, (tuple, list)) and len(r) == 2 and r[0] and r[1]:
        out = out[(out.date >= pd.Timestamp(r[0])) & (out.date <= pd.Timestamp(r[1]))]
    if f["f_dow"] and len(f["f_dow"]) < 7:
        out = out[out.dow_name.isin(f["f_dow"])]
    if f["f_week"] == "Hari kerja":
        out = out[out.is_weekend == 0]
    elif f["f_week"] == "Akhir pekan":
        out = out[out.is_weekend == 1]
    if f["f_holiday"] == "Hari biasa":
        out = out[(out.is_holiday == 0) & (out.is_joint_leave == 0)]
    elif f["f_holiday"].startswith("Libur"):
        out = out[(out.is_holiday == 1) | (out.is_joint_leave == 1)]
    if f["f_ramadan"] == "Periode Ramadan":
        out = out[out.is_ramadan == 1]
    elif f["f_ramadan"].startswith("H-3"):
        out = out[out.lebaran_window == 1]
    elif f["f_ramadan"].startswith("Di luar"):
        out = out[(out.is_ramadan == 0) & (out.lebaran_window == 0)]
    if "actual_weather_cond" in out.columns and f["f_weather"] and len(f["f_weather"]) < len(config.WEATHER_CATEGORIES):
        out = out[out.actual_weather_cond.isin(f["f_weather"])]
    if f["f_member"] != ALL:
        flag = 1 if f["f_member"] == "Member" else 0
        m = data.daily_by_member()
        m = m[m.is_member == flag][["date_key", "net_sales", "receipts"]]
        out = out.merge(m, on="date_key", how="left")
        out["total_net_sales"] = out.net_sales.fillna(0)
        out["transaction_count"] = out.receipts.fillna(0)
        out["has_sales"] = (out.transaction_count > 0).astype(int)
        out = out.drop(columns=["net_sales", "receipts"])
    return out


def inline(col, name: str):
    """Satu filter langsung pada kolom (tanpa expander); nilai tetap tersimpan lintas halaman."""
    wk = _sticky(name, DEFAULTS[name])
    opts = {"f_member": [ALL, "Member", "Non-member"]}[name]
    col.selectbox(LABELS[name], opts, key=wk, on_change=_save, args=(name, wk))
    st.session_state[name] = st.session_state[wk]
    return st.session_state[name]
