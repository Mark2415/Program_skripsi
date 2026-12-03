"""View 2 — Sales Pattern & Calendar (EDA historis)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from scipy import stats

from lib import config, data, filters, ui

ui.require_db()
ui.page_header("Sales Pattern & Calendar", "Pola historis: hari, jam, kalender, dan periode budaya (hanya hari buka)")

d = data.weather()
lo, hi = d[d.has_sales == 1].date.min().date(), d[d.has_sales == 1].date.max().date()
fv = filters.bar(["f_range", "f_dow", "f_week", "f_holiday", "f_ramadan", "f_weather", "f_member"], bounds=(lo, hi))
d = filters.apply_daily(d, fv)
op = d[d.has_sales == 1].copy()
if op.empty:
    st.warning("Tidak ada hari buka pada kombinasi filter ini.")
    st.stop()

# ── KPI ──────────────────────────────────────────────────────
dow_mean = op.groupby("dow_name").total_net_sales.mean().reindex(config.DOW_ID).dropna()
peak = dow_mean.idxmax()
ram, non = op[op.is_ramadan == 1].total_net_sales, op[op.is_ramadan == 0].total_net_sales
ram_diff = (ram.mean() / non.mean() - 1) * 100 if len(ram) and len(non) else np.nan
ram_p = stats.mannwhitneyu(ram, non, alternative="two-sided").pvalue if len(ram) > 2 and len(non) > 2 else np.nan
ticket = op.total_net_sales.sum() / op.transaction_count.sum()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Rata-rata harian", ui.rp(op.total_net_sales.mean()))
c2.metric("Hari puncak", peak, ui.rp(dow_mean.max()), delta_color="off")
c3.metric("Selisih Ramadan", ui.pct(ram_diff), f"p = {ui.num(ram_p, 3)}" if not np.isnan(ram_p) else None, delta_color="off")
c4.metric("Rata-rata nilai per struk", ui.rp(ticket))
if not np.isnan(ram_p) and ram_p >= 0.05:
    st.caption("Selisih Ramadan **tidak signifikan** pada tingkat 5% (uji Mann-Whitney); hanya dua siklus Ramadan teramati dan efeknya tercampur akhir pekan.")

def _units(df: pd.DataFrame, label: str) -> pd.DataFrame:
    """Tabel dengan satuan pada setiap judul kolom, angka berpemisah ribuan, dan kolom persentase."""
    out = pd.DataFrame({label: df["nama"],
                        "Jumlah struk (struk)": df["receipt"].map(lambda v: ui.num(v, 0)),
                        "Porsi struk (%)": (df["receipt"] / df["receipt"].sum() * 100).map(lambda v: ui.num(v, 1)),
                        "Net Sales (Rp)": df["net_sales"].map(lambda v: ui.num(v, 0)),
                        "Porsi Net Sales (%)": (df["net_sales"] / df["net_sales"].sum() * 100).map(lambda v: ui.num(v, 1))})
    return out


t1, t2, t3, t4 = st.tabs(["Heatmap hari × jam", "Dampak kalender", "Pola hari dan bulan", "Tipe order dan pembayaran"])
with t1:
    # ── Heatmap hari x jam ───────────────────────────────────────
    st.markdown("**"+"Heatmap hari × jam: rata-rata jumlah struk per jam"+"**")
    h = data.hour_heatmap()
    h = h[pd.to_datetime(h.full_date).isin(op.date)]
    n_per_dow = op.groupby("dow").size()
    piv = h.groupby(["dow", "hour"]).n_receipt.sum().unstack(fill_value=0).reindex(range(7)).fillna(0)
    piv = piv.div(n_per_dow.reindex(range(7)).replace(0, np.nan), axis=0)
    fig = go.Figure(go.Heatmap(z=piv.values, x=[f"{int(x):02d}:00" for x in piv.columns], y=config.DOW_ID,
                               colorscale="YlOrRd", colorbar=dict(title=dict(text="Struk per jam<br>(rata-rata)")),
                               hovertemplate="Hari: %{y}<br>Jam: %{x}<br>Rata-rata: %{z:.2f} struk per jam<extra></extra>"))
    fig.update_yaxes(autorange="reversed", title="Hari dalam seminggu")
    fig.update_xaxes(title="Jam (WIB, awal jam; mis. 16:00 = pukul 16.00 sampai 16.59)")
    ui.show_plot(fig, "heatmap", height=ui.CHART_H_WIDE, title="Heatmap hari × jam",
                 chart_title="Rata-rata jumlah struk (transaksi) per jam menurut hari dan jam")
    st.caption("Cara membaca: warna tiap kotak = rata-rata jumlah struk dalam satu jam pada hari tersebut "
               "(total struk pada kombinasi hari-jam dibagi jumlah hari buka untuk hari itu). Sumbu X = jam; sumbu Y = hari dalam seminggu. "
               "Semakin gelap, semakin ramai.")
    if fv["f_member"] != filters.ALL:
        st.caption("Heatmap menghitung seluruh struk; filter keanggotaan tidak berlaku pada heatmap.")
    top = piv.stack().sort_values(ascending=False).head(3)
    st.caption("Slot tersibuk: " + "; ".join(f"{config.DOW_ID[int(i)]} {int(j):02d}:00 ({v:.1f} struk per jam)" for (i, j), v in top.items()))

with t2:
    # ── Dampak kalender dan budaya ───────────────────────────────
    st.markdown("**"+"Dampak kalender dan periode budaya"+"**")
    full = d[(d.date >= op.date.min()) & (d.date <= op.date.max())]
    rows = []
    defs = [("Hari biasa (bukan Ramadan/libur/Lebaran)", lambda x: (x.is_ramadan == 0) & (x.is_holiday == 0) & (x.lebaran_window == 0)),
            ("Periode Ramadan", lambda x: x.is_ramadan == 1),
            ("H-3 s.d. H+3 Lebaran", lambda x: x.lebaran_window == 1),
            ("Libur nasional / cuti bersama", lambda x: (x.is_holiday == 1) | (x.is_joint_leave == 1)),
            ("Tanggal gajian (25-31)", lambda x: x.is_payday == 1),
            ("Akhir pekan", lambda x: x.is_weekend == 1),
            ("Hari kerja", lambda x: x.is_weekend == 0)]
    for label, fn in defs:
        cal_n = int(fn(full).sum()); sub = op[fn(op)]
        rows.append({"Periode": label, "Hari kalender": cal_n, "Hari buka": len(sub),
                     "Rata-rata Net Sales": sub.total_net_sales.mean() if len(sub) else np.nan,
                     "Rata-rata transaksi": sub.transaction_count.mean() if len(sub) else np.nan})
    cal_tbl = pd.DataFrame(rows)
    shown = cal_tbl.copy()
    shown["Rata-rata Net Sales"] = shown["Rata-rata Net Sales"].map(lambda v: ui.num(v, 0) if pd.notna(v) else "tutup / tidak ada data")
    shown["Rata-rata transaksi"] = shown["Rata-rata transaksi"].map(lambda v: ui.num(v, 1) if pd.notna(v) else "-")
    shown = shown.rename(columns={"Hari kalender": "Hari kalender (hari)", "Hari buka": "Hari buka (hari)",
                                  "Rata-rata Net Sales": "Rata-rata Net Sales (Rp per hari)",
                                  "Rata-rata transaksi": "Rata-rata transaksi (struk per hari)"})
    ui.show_df(shown)
    st.caption("Hari kalender = jumlah hari pada periode itu; hari buka = hari yang ada transaksi. Net Sales dalam Rupiah (Rp); transaksi = jumlah struk unik.")
    leb = cal_tbl[cal_tbl.Periode.str.contains("Lebaran")].iloc[0]
    if leb["Hari buka"] == 0 or leb["Hari buka"] < leb["Hari kalender"]:
        st.caption(f"Pada jendela Lebaran hanya {int(leb['Hari buka'])} dari {int(leb['Hari kalender'])} hari kalender yang ada transaksi; "
                   "kafe kemungkinan tutup sehingga efek Lebaran tidak dapat diukur dari data ini.")

with t3:
    # ── Pola hari dan bulan ──────────────────────────────────────
    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("**"+"Net Sales per hari dalam minggu"+"**")
        fig_b = go.Figure()
        for nm in config.DOW_ID:
            s = op[op.dow_name == nm].total_net_sales
            if len(s): fig_b.add_trace(go.Box(y=s, name=nm[:3], showlegend=False, marker_color=config.COLORS["accent"]))
        fig_b.update_yaxes(title="Net Sales harian (Rp)")
        fig_b.update_xaxes(title="Hari dalam seminggu")
        ui.show_plot(fig_b, "dow_box", title="Net Sales per hari dalam minggu")
    with col_b:
        st.markdown("**"+"Net Sales bulanan"+"**")
        mon = op.groupby(op.date.dt.to_period("M")).agg(total=("total_net_sales", "sum"), hari=("has_sales", "sum")).reset_index()
        mon["bulan"] = mon.date.astype(str)
        fig_m = go.Figure(go.Bar(x=mon.bulan, y=mon.total, marker_color=config.COLORS["backtest"],
                                 customdata=mon.hari, hovertemplate="%{x}<br>Rp %{y:,.0f}<br>%{customdata} hari buka"))
        fig_m.update_yaxes(title="Total Net Sales per bulan (Rp)"); fig_m.update_xaxes(title="Bulan")
        ui.show_plot(fig_m, "monthly", title="Net Sales bulanan")

with t4:
    mix = data.order_payment_mix()
    col_c, col_d = st.columns(2)
    with col_c:
        st.markdown("**"+"Tipe order"+"**")
        ui.show_df(_units(mix["order"], "Tipe order"))
    with col_d:
        st.markdown("**"+"Metode pembayaran"+"**")
        ui.show_df(_units(mix["payment"], "Metode pembayaran"))
    st.caption("Satuan: Jumlah struk = jumlah transaksi unik (struk); Net Sales = penjualan bersih dalam Rupiah (Rp); "
               "Porsi struk = persentase dari seluruh struk; Porsi Net Sales = persentase dari seluruh Net Sales.")
    st.caption("Pola ini bersifat deskriptif dan saling berkorelasi (mis. Ramadan vs akhir pekan); bukan efek kausal.")
