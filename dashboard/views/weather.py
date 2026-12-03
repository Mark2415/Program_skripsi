"""View 3 — Weather Impact Analysis (cuaca aktual historis; EDA saja)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from scipy import stats

from lib import config, data, filters, ui

ui.require_db()
ui.page_header("Weather Impact Analysis", "Hubungan cuaca aktual historis dengan Net Sales harian (deskriptif, bukan prediktor D+1)")

w = data.weather()
lo, hi = w[w.has_sales == 1].date.min().date(), w[w.has_sales == 1].date.max().date()
fv = filters.bar(["f_range", "f_dow", "f_week", "f_holiday", "f_ramadan", "f_weather", "f_member"], bounds=(lo, hi))
w = filters.apply_daily(w, fv)
w = w[(w.has_sales == 1) & w.actual_weather_cond.notna()].copy()
if w.empty:
    st.warning("Tidak ada data cuaca untuk kombinasi filter ini.")
    st.stop()

w["kelompok"] = np.where(w.actual_weather_cond.isin(["Hujan Ringan", "Hujan Lebat"]), "Hujan", "Kering")
dry, wet = w[w.kelompok == "Kering"].total_net_sales, w[w.kelompok == "Hujan"].total_net_sales
rho, p = stats.spearmanr(w.actual_rainfall_mm, w.total_net_sales, nan_policy="omit")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Rata-rata Net Sales (kering)", ui.rp(dry.mean()), f"{len(dry)} hari", delta_color="off")
c2.metric("Rata-rata Net Sales (hujan)", ui.rp(wet.mean()), f"{len(wet)} hari", delta_color="off")
monthly_rain = w.groupby(w.date.dt.to_period("M")).actual_rainfall_mm.sum().mean()
c3.metric("Rata-rata curah hujan bulanan", f"{ui.num(monthly_rain, 1)} mm", f"{ui.num(w.actual_rainfall_mm.mean(), 1)} mm/hari", delta_color="off")
c4.metric("Korelasi Spearman (hujan vs penjualan)", ui.num(rho, 3), f"p = {ui.num(p, 3)}", delta_color="off")
st.caption("Kering = Cerah + Berawan; Hujan = Hujan Ringan + Hujan Lebat. Korelasi mendekati nol berarti cuaca bukan pendorong utama penjualan harian.")

cat = w.groupby("actual_weather_cond").total_net_sales.agg(["count", "mean", "median"]).reset_index()
order = ["Cerah", "Berawan", "Hujan Ringan", "Hujan Lebat"]
cat["o"] = cat.actual_weather_cond.map({k: i for i, k in enumerate(order)}).fillna(9)
cat = cat.sort_values("o")
t1, t2 = st.tabs(["Hujan dan suhu", "Kategori cuaca"])
def _bin_stats(x: pd.Series, y: pd.Series, bins: list, labels: list) -> pd.DataFrame:
    """Rata-rata dan median Net Sales per rentang nilai x (curah hujan atau suhu)."""
    g = pd.cut(x, bins=bins, labels=labels, right=False, include_lowest=True)
    s = pd.DataFrame({"rentang": g, "y": y}).dropna().groupby("rentang", observed=True).y.agg(["count", "mean", "median"]).reset_index()
    return s


def _bin_chart(s: pd.DataFrame, kind: str, xtitle: str, color: str) -> go.Figure:
    """Bar: rata-rata per rentang (n hari di atas batang). Garis: rata-rata dan median. Rupiah pada sumbu Y."""
    hov = "%{x}<br>%{fullData.name}: Rp %{y:,.0f}<extra></extra>"
    fig = go.Figure()
    if kind == "Garis":
        fig.add_trace(go.Scatter(x=s.rentang.astype(str), y=s["mean"], name="Rata-rata", mode="lines+markers", line=dict(color=color, width=3), hovertemplate=hov))
        fig.add_trace(go.Scatter(x=s.rentang.astype(str), y=s["median"], name="Median", mode="lines+markers", line=dict(color=config.COLORS["muted"], width=2, dash="dot"), hovertemplate=hov))
    else:
        fig.add_trace(go.Bar(x=s.rentang.astype(str), y=s["mean"], name="Rata-rata", marker_color=color,
                             text=[f"{int(n)} hari" for n in s["count"]], textposition="outside", cliponaxis=False, hovertemplate=hov))
    fig.update_xaxes(title=xtitle, type="category")
    fig.update_yaxes(title="Rata-rata Net Sales harian (Rp)", rangemode="tozero", tickformat=",.0f")
    return fig


with t1:
    kind = st.segmented_control("Bentuk diagram", ["Bar", "Garis", "Sebaran"], default="Bar", key="wx_kind", label_visibility="collapsed") or "Bar"
    c_a, c_b = st.columns(2)
    with c_a:
        st.markdown("**Curah hujan vs Net Sales (rata-rata per rentang curah hujan)**")
        if kind == "Sebaran":
            fig = px.scatter(w, x="actual_rainfall_mm", y="total_net_sales", color="dow_name", opacity=.6,
                             labels={"actual_rainfall_mm": "Curah hujan harian (mm)", "total_net_sales": "Net Sales harian (Rp)", "dow_name": "Hari"},
                             category_orders={"dow_name": config.DOW_ID})
            fig.update_yaxes(tickformat=",.0f")
        else:
            rs = _bin_stats(w.actual_rainfall_mm, w.total_net_sales, [0, 0.1, 1, 5, 10, 20, 1e9],
                            ["Tidak hujan (0 mm)", "0,1-1 mm", "1-5 mm", "5-10 mm", "10-20 mm", "20+ mm"])
            fig = _bin_chart(rs, kind, "Curah hujan harian (mm)", config.COLORS["accent"])
        ui.show_plot(fig, "rain_scatter", title="Curah hujan vs Net Sales", chart_title="Net Sales harian menurut curah hujan")
    with c_b:
        st.markdown("**Suhu vs Net Sales (rata-rata per rentang suhu)**")
        if kind == "Sebaran":
            fig = px.scatter(w, x="actual_temp_c", y="total_net_sales", color="kelompok", opacity=.6,
                             labels={"actual_temp_c": "Suhu rata-rata harian (°C)", "total_net_sales": "Net Sales harian (Rp)", "kelompok": "Cuaca"})
            fig.update_yaxes(tickformat=",.0f")
        else:
            tt = w.actual_temp_c.dropna()
            edges = sorted(set(np.round(np.quantile(tt, [0, .2, .4, .6, .8, 1]), 1)))
            if len(edges) >= 3:
                edges[-1] = edges[-1] + 0.1
                labels = [f"{ui.num(a, 1)}-{ui.num(b, 1)} °C" for a, b in zip(edges[:-1], edges[1:])]
                ts = _bin_stats(w.actual_temp_c, w.total_net_sales, edges, labels)
                fig = _bin_chart(ts, kind, "Suhu rata-rata harian (°C)", config.COLORS["backtest"])
            else:
                fig = go.Figure(); fig.add_annotation(text="Data suhu tidak cukup untuk dikelompokkan", showarrow=False)
        ui.show_plot(fig, "temp_scatter", title="Suhu vs Net Sales", chart_title="Net Sales harian menurut suhu rata-rata")
    st.caption("Bar: tinggi batang = rata-rata Net Sales harian (Rp) pada rentang itu; angka di atas batang = jumlah hari. "
               "Garis: rata-rata dan median per rentang. Sebaran: satu titik = satu hari (Net Sales dalam Rp). "
               "Rentang hujan tetap; rentang suhu dibagi lima kelompok dengan jumlah hari kurang lebih sama.")
with t2:
    c_c, c_d = st.columns([1, 1])
    with c_c:
        st.markdown("**Net Sales per kategori cuaca**")
        fig = go.Figure(go.Bar(x=cat.actual_weather_cond, y=cat["mean"], marker_color=config.COLORS["accent"],
                               text=[f"n={int(n)}" for n in cat["count"]], textposition="outside"))
        fig.update_yaxes(title="Rata-rata Net Sales harian (Rp)", tickformat=",.0f"); fig.update_xaxes(title="Kategori cuaca (n = jumlah hari)")
        ui.show_plot(fig, "cat_bar", title="Net Sales per kategori cuaca", chart_title="Rata-rata Net Sales harian menurut kategori cuaca")
    with c_d:
        ui.show_df(pd.DataFrame({"Kategori cuaca": cat.actual_weather_cond, "Jumlah hari (hari)": cat["count"].map(lambda v: ui.num(v, 0)),
                                 "Rata-rata Net Sales (Rp per hari)": cat["mean"].map(lambda v: ui.num(v, 0)),
                                 "Median Net Sales (Rp per hari)": cat["median"].map(lambda v: ui.num(v, 0))}))
with t2:
    st.warning("Kategori **Berawan** hanya muncul sangat jarang pada data; bandingkan kelompok Kering vs Hujan. "
               "Filter hari kerja / akhir pekan membantu memisahkan efek akhir pekan, yang volumenya jauh lebih besar.")
