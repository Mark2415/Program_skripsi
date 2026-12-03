"""View 4 — Menu Forecast Engine (horizon D+1, dukungan keputusan per menu)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go

from lib import config, data, filters, ui

ui.require_db()
ui.page_header("Menu Forecast Engine", "Prediksi jumlah porsi per menu untuk D+1, riwayat, dan backtest")

fd, fx, panel = data.forecast_d1(), data.forecast_extract(), data.menu_panel()
if not ui.need(fd, "forecast_d1.csv") or not ui.need(fx, "forecast_extract.csv"):
    st.stop()

prod = data.products()
d1 = fd.Date.iloc[0]
avg28 = data.avg28_by_menu(panel)
ref = data.reference_totals(panel, d1)
tot = float(fd.Forecast_Qty.sum())
meta = data.champion_meta() or {}

# ── Tabel utama: forecast vs rata-rata 28 hari ───────────────
tbl = fd.merge(prod[["product_name", "category_name"]], left_on="Product_Name", right_on="product_name", how="left")
tbl["Avg28"] = tbl.Product_Name.map(avg28)
tbl["Selisih"] = tbl.Forecast_Qty - tbl.Avg28
tbl["Selisih_pct"] = np.where(tbl.Avg28 > 0, (tbl.Forecast_Qty / tbl.Avg28 - 1) * 100, np.nan)

cats = ["Semua kategori"] + sorted(tbl.category_name.dropna().unique())
# ── KPI ──────────────────────────────────────────────────────
rm = data.raw_material_stockout()
c1, c2, c3, c4 = st.columns(4)
c1.metric(f"Forecast {d1.date()}", f"{ui.num(tot, 1)} porsi (Σ)", ui.pct((tot / ref['avg28'] - 1) * 100) + " vs rata-rata 28 hari", delta_color="off")
c2.metric("Rata-rata 28 hari buka", f"{ui.num(ref['avg28'], 1)} porsi", f"{len(ref['same_dow'])} {config.DOW_ID[d1.dayofweek]} terakhir: {ui.num(ref['same_dow_avg'], 1)}", delta_color="off")
if len(rm):
    last = rm.iloc[-1]
    c3.metric("Bahan baku saldo ≤ 0 (H-1)", ui.pct(last.rm_ratio * 100, 0, sign=False), f"{int(last.n)} bahan baku dipantau", delta_color="off")
else:
    c3.metric("Bahan baku saldo ≤ 0 (H-1)", "-")
mix = tbl.model.value_counts()
c4.metric("Model terpilih", meta.get("champion", "-"), "; ".join(f"{k} {v}" for k, v in mix.items()), delta_color="off")
st.caption("Indikator bahan baku bersifat kasar: saldo stok kumulatif tanpa saldo awal, sehingga bukan ukuran kehabisan stok yang pasti. "
           "Stok per menu tidak dipakai model (hampir tidak tercatat).")

# ── Filter produk (sesuai mockup: di bawah KPI) ───────────────
f1, f2, f3, f4 = ui.filter_bar(4, [1, 1.4, 1, 1.2])
cat = f1.selectbox("Kategori", cats)
pool = tbl if cat == cats[0] else tbl[tbl.category_name == cat]
menus = ["Semua menu (total)"] + pool.sort_values("Forecast_Qty", ascending=False).Product_Name.tolist()
menu = f2.selectbox("Product Name", menus)
n_days = f3.select_slider("Rentang riwayat (hari)", options=[30, 60, 90, 150], value=60)
_wk = filters._sticky("f_dtype", filters.DEFAULTS["f_dtype"])
f4.multiselect("Tipe data", ["Aktual", "Backtest", "Forecast"], key=_wk, on_change=filters._save, args=("f_dtype", _wk))
dtypes = st.session_state[_wk]
if not dtypes:
    st.info("Pilih minimal satu Tipe data (Aktual, Backtest, atau Forecast) agar grafik tampil.")

t1, t2, t3 = st.tabs(["Riwayat dan forecast", "Top 10 menu", "Dukungan keputusan"])
with t1:
    # ── Timeline ─────────────────────────────────────────────────
    st.markdown("**"+"Riwayat, backtest, dan forecast D+1"+"**")
    names = tbl.Product_Name.tolist() if menu == menus[0] and cat == cats[0] else (pool.Product_Name.tolist() if menu == menus[0] else [menu])
    hist = panel[panel.product_name.isin(names)].groupby("date").qty_sold.sum().sort_index()
    hist = hist[hist.index > hist.index.max() - pd.Timedelta(days=n_days)]
    bt = fx[(fx.Data_Type == "Backtest") & fx.Product_Name.isin(names)].groupby("Date").Forecast_Qty.sum().sort_index()
    bt = bt[bt.index > hist.index.max() - pd.Timedelta(days=n_days)]
    f_val = float(tbl[tbl.Product_Name.isin(names)].Forecast_Qty.sum())
    fig = go.Figure()
    if "Backtest" in dtypes and bt.empty:
        st.caption("Backtest kosong pada rentang/menu ini (backtest hanya 150 hari validasi).")
    if "Aktual" in dtypes: fig.add_trace(go.Scatter(x=hist.index, y=hist.values, name="Aktual", mode="lines+markers", line=dict(color=config.COLORS["actual"])))
    if "Backtest" in dtypes: fig.add_trace(go.Scatter(x=bt.index, y=bt.values, name="Backtest", mode="lines", line=dict(color=config.COLORS["backtest"], dash="dash")))
    if "Forecast" in dtypes: fig.add_trace(go.Scatter(x=[d1], y=[f_val], name="Forecast D+1", mode="markers+text", text=[ui.num(f_val, 1)], textposition="top center",
                             marker=dict(size=13, color=config.COLORS["forecast"], symbol="diamond")))
    fig.update_yaxes(title="Porsi per hari" + (" (total)" if len(names) > 1 else "")); fig.update_xaxes(title="Tanggal")
    ui.show_plot(fig, "timeline", height=ui.CHART_H_WIDE, title="Riwayat, backtest, dan forecast D+1", chart_title="Aktual, prediksi backtest, dan forecast D+1 (porsi per hari)")
    st.caption(f"Menampilkan: **{menu}**" + ("" if cat == cats[0] else f" · kategori {cat}") + ". Hari tutup tidak digambarkan. "
               "Backtest hanya tersedia pada 150 hari validasi.")

with t2:
    # ── Top 10 dan perbandingan ──────────────────────────────────
    col_a, col_b = st.columns([1, 1.25])
    top10 = pool.sort_values("Forecast_Qty", ascending=False).head(10)
    with col_a:
        st.markdown("**"+"Top 10 menu D+1"+"**")
        fig_t = go.Figure(go.Bar(x=top10.Forecast_Qty, y=top10.Product_Name, orientation="h", marker_color=config.COLORS["forecast"],
                                 text=[ui.num(v, 1) for v in top10.Forecast_Qty], textposition="auto"))
        fig_t.update_layout(yaxis=dict(autorange="reversed"))
        fig_t.update_xaxes(title="Forecast (porsi)"); fig_t.update_yaxes(title="Menu")
        ui.show_plot(fig_t, "top10", title="Top 10 menu D+1", chart_title="10 menu dengan forecast porsi tertinggi untuk D+1")
    with col_b:
        st.markdown("**"+"Forecast vs rata-rata 28 hari"+"**")
        show = top10[["Product_Name", "tier", "model", "Forecast_Qty", "Avg28", "Selisih_pct"]].copy()
        show.columns = ["Menu", "Tier", "Model", "Forecast (porsi)", "Rata-rata 28 hari (porsi per hari)", "Selisih (%)"]
        for c in ("Forecast (porsi)", "Rata-rata 28 hari (porsi per hari)"): show[c] = show[c].map(lambda v: ui.num(v, 1))
        show["Selisih (%)"] = show["Selisih (%)"].map(lambda v: ui.pct(v, 0) if pd.notna(v) else "-")
        ui.show_df(show)
        st.caption("Satuan: Forecast = jumlah porsi untuk D+1; rata-rata 28 hari = porsi per hari buka; selisih = (forecast / rata-rata 28 hari - 1) dalam persen.")

with t3:
    # ── Dukungan keputusan ───────────────────────────────────────
    st.markdown("**"+"Dukungan keputusan operasional (D+1)"+"**")
    cand = tbl[(tbl.Avg28 >= 1)].sort_values("Selisih", ascending=False).head(5)
    with st.container(border=True):
        st.markdown(f"**Tanggal target:** {d1.date()} ({config.DOW_ID[d1.dayofweek]})")
        st.markdown(f"**Review kebutuhan staf:** perkiraan total **{ui.num(tot, 0)} porsi** (pembanding rata-rata 28 hari {ui.num(ref['avg28'], 0)}; "
                    f"{config.DOW_ID[d1.dayofweek]} terakhir {ui.num(ref['same_dow_avg'], 0)}).")
        if len(cand):
            st.markdown("**Review persiapan menu** (kenaikan terbesar vs rata-rata 28 hari): " +
                        "; ".join(f"{r.Product_Name} ({ui.num(r.Forecast_Qty, 1)} vs {ui.num(r.Avg28, 1)})" for r in cand.itertuples()))
        st.caption("Prediksi per menu adalah keluaran langsung model per menu, bukan heuristik proporsional. "
                   "Konversi ke kebutuhan bahan baku (BOM) di luar lingkup penelitian.")

    # ── Unduh ────────────────────────────────────────────────────
    dl = tbl[["Date", "Product_Name", "category_name", "tier", "model", "Forecast_Qty", "Avg28", "Selisih_pct"]].sort_values("Forecast_Qty", ascending=False)
    st.download_button("Unduh forecast D+1 (CSV)", dl.to_csv(index=False).encode("utf-8"), file_name=f"forecast_d1_{d1.date()}.csv", mime="text/csv")
    with st.expander("Seluruh menu yang diprediksi"):
        ui.show_df(dl.rename(columns={"Date": "Tanggal", "Product_Name": "Menu", "category_name": "Kategori", "tier": "Tier", "model": "Model",
                                      "Forecast_Qty": "Forecast (porsi)", "Avg28": "Rata-rata 28 hari (porsi per hari)", "Selisih_pct": "Selisih (%)"})
                   .round({"Forecast (porsi)": 1, "Rata-rata 28 hari (porsi per hari)": 1, "Selisih (%)": 0}))
