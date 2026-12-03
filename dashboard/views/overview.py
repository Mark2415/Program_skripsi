"""View 1 — Sales Monitoring: KPI harian, backtest vs aktual, target D+1."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st
import plotly.graph_objects as go

from lib import config, data, filters, ui

ui.require_db()
ui.page_header("Sales Monitoring", "KPI harian, prediksi backtest vs aktual, dan target operasional D+1")

d = data.daily()
f1, f2, f5, _ = ui.filter_bar(4, [1, 1.3, 1, 1.4])
fv = {**filters.DEFAULTS, "f_member": filters.inline(f5, "f_member")}
d = filters.apply_daily(d, fv)
op = d[d.has_sales == 1].copy()
if op.empty:
    st.warning("Tidak ada hari buka untuk filter ini.")
    st.stop()
fx, fd, panel = data.forecast_extract(), data.forecast_d1(), data.menu_panel()
end = data.data_end()

sel_in = f1.date_input("Tanggal simulasi", value=end.date(), min_value=op.date.min().date(), max_value=end.date())
n_days = f2.select_slider("Rentang grafik (hari)", options=[7, 14, 30, 60, 150], value=7)

sel = pd.Timestamp(sel_in)
prev_open = op[op.date <= sel]
if prev_open.empty:
    st.warning("Belum ada transaksi pada atau sebelum tanggal ini.")
    st.stop()
if prev_open.date.max() != sel:
    sel = prev_open.date.max()
    st.info(f"Tidak ada transaksi pada tanggal yang dipilih (toko tutup atau data kosong). Ditampilkan: **{sel.date()}**.")
row = op[op.date == sel].iloc[0]
base = op[(op.date < sel)].tail(28)

# ── KPI ──────────────────────────────────────────────────────
c1, c2, c3, c4 = st.columns(4)
dn = (row.total_net_sales / base.total_net_sales.mean() - 1) * 100 if len(base) else None
dt = (row.transaction_count / base.transaction_count.mean() - 1) * 100 if len(base) else None
c1.metric("Net Sales aktual", ui.rp(row.total_net_sales), ui.pct(dn) + " vs rata-rata 28 hari" if dn is not None else None)
c3.metric("Transaksi (struk unik)", ui.num(row.transaction_count, 0), ui.pct(dt) + " vs rata-rata 28 hari" if dt is not None else None)

bt = None
if fx is not None:
    b = fx[(fx.Data_Type == "Backtest")]
    bt = b.groupby("Date").agg(actual=("Actual_Qty", "sum"), pred=("Forecast_Qty", "sum")).reset_index()
bt_row = bt[bt.Date == sel] if bt is not None else None
if bt_row is not None and len(bt_row):
    r = bt_row.iloc[0]
    c2.metric("Prediksi backtest hari ini", f"{ui.num(r.pred, 1)} porsi", f"Aktual {ui.num(r.actual, 0)} porsi", delta_color="off")
else:
    c2.metric("Prediksi backtest hari ini", "-", "di luar jendela backtest", delta_color="off")

lm = data.live_meta()
wf = (lm or {}).get("weather") or {}
if wf.get("temp") is not None:
    c4.metric("Prakiraan cuaca D+1", f"{wf['temp']:.1f}°C", f"{wf.get('cond', '-')} · {wf.get('rain', 0):.1f} mm", delta_color="off")
else:
    c4.metric("Prakiraan cuaca D+1", "-", "belum dimuat (halaman Prediksi)", delta_color="off")
st.caption(f"Tanggal simulasi: {sel.date()} | Data terakhir di data warehouse: {end.date()}. "
           "Model memakai cuaca aktual H-1; prakiraan D+1 hanya ditampilkan sebagai informasi.")

tab_a, tab_b = st.tabs(["Backtest dan Net Sales", "Target operasional D+1"])
with tab_a:
    col_l, col_r = st.columns(2)
    with col_l:
        # ── Backtest vs aktual ───────────────────────────────────────
        st.markdown("**Backtest vs aktual (total porsi harian)**")
        if bt is None:
            st.warning("Berkas forecast_extract.csv belum tersedia. Jalankan 03_Analisis.ipynb lalu muat ulang halaman.")
        else:
            win = bt[(bt.Date <= sel) & (bt.Date > sel - pd.Timedelta(days=n_days))].sort_values("Date")
            if win.empty:
                st.info("Tidak ada data backtest pada rentang ini. Backtest hanya mencakup 150 hari validasi terakhir.")
            else:
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=win.Date, y=win.actual, name="Aktual", mode="lines+markers", line=dict(color=config.COLORS["actual"])))
                fig.add_trace(go.Scatter(x=win.Date, y=win.pred, name="Prediksi backtest", mode="lines+markers",
                                         line=dict(color=config.COLORS["backtest"], dash="dash")))
                fig.update_yaxes(title="Porsi (Σ menu yang dinilai)")
                ui.show_plot(fig, "bt_vs_actual")
                wape = (win.actual - win.pred).abs().sum() / win.actual.sum() * 100
                bias = (win.pred.sum() - win.actual.sum()) / win.actual.sum() * 100
                st.caption(f"Pada rentang ini: WAPE total {ui.pct(wape, sign=False)}, bias {ui.pct(bias)}. "
                           "Model per menu cenderung meredam lonjakan sesaat; baca sebagai pola, bukan titik harian.")

    with col_r:
        st.markdown("**Net Sales harian**")
        win_n = op[(op.date <= sel) & (op.date > sel - pd.Timedelta(days=n_days))]
        ma = d.set_index("date").total_net_sales.where(d.set_index("date").has_sales == 1).rolling(28, min_periods=7).mean()
        fig2 = go.Figure()
        fig2.add_trace(go.Bar(x=win_n.date, y=win_n.total_net_sales, name="Net Sales", marker_color=config.COLORS["muted"]))
        fig2.add_trace(go.Scatter(x=win_n.date, y=ma.reindex(win_n.date).values, name="MA 28 hari", line=dict(color=config.COLORS["accent"])))
        fig2.add_trace(go.Scatter(x=[sel], y=[row.total_net_sales], mode="markers", name="Tanggal simulasi",
                                  marker=dict(size=11, color=config.COLORS["forecast"])))
        fig2.update_yaxes(title="Rupiah")
        ui.show_plot(fig2, "net_sales")
        st.caption("Net Sales dan jumlah transaksi adalah indikator pemantauan (aktual), bukan target model. "
                   "Net Sales per item berasal dari alokasi proporsional nilai bersih diterima per struk.")

with tab_b:
    # ── Target D+1 ───────────────────────────────────────────────
    left, right = st.columns(2)
    if fd is None:
        st.warning("Berkas forecast_d1.csv belum tersedia.")
    else:
        d1 = fd.Date.iloc[0]
        ref = data.reference_totals(panel, d1)
        tot = fd.Forecast_Qty.sum()
        with left:
            st.markdown(f"**Forecast total porsi {d1.date()} ({config.DOW_ID[d1.dayofweek]})**")
            comp = pd.DataFrame({"Pembanding": ["Forecast D+1", "Rata-rata 28 hari buka", f"Rata-rata {len(ref['same_dow'])} hari {config.DOW_ID[d1.dayofweek]} terakhir"],
                                 "Porsi": [tot, ref["avg28"], ref["same_dow_avg"]]})
            fig3 = go.Figure(go.Bar(x=comp.Porsi, y=comp.Pembanding, orientation="h",
                                    marker_color=[config.COLORS["forecast"], config.COLORS["muted"], config.COLORS["muted"]],
                                    text=[ui.num(v, 1) for v in comp.Porsi], textposition="auto"))
            fig3.update_layout(height=230, yaxis=dict(autorange="reversed"))
            ui.show_plot(fig3, "d1_bar")
        with right:
            st.markdown("**Ringkasan target**")
            st.metric("Forecast Σ porsi", ui.num(tot, 1), ui.pct((tot / ref["avg28"] - 1) * 100) + " vs rata-rata 28 hari", delta_color="off")
            st.write(f"- Menu diprediksi: **{len(fd)}** (menu yang masih dijual 60 hari terakhir)")
            mix = fd.model.value_counts()
            st.write("- Model: " + ", ".join(f"{k} ({v})" for k, v in mix.items()))
            st.write("- Prakiraan cuaca D+1: " + (f"{wf.get('cond', '-')} ({wf.get('rain', 0):.1f} mm)" if wf.get("temp") is not None else "belum dimuat"))
            st.write("- Net Sales dan transaksi D+1: tidak diprediksi (indikator pemantauan)")
        if bt is not None and len(bt):
            bias_all = (bt.pred.sum() - bt.actual.sum()) / bt.actual.sum() * 100
            st.caption(f"Pada seluruh backtest, total prediksi berbeda {ui.pct(bias_all)} dari aktual (bias). "
                       "Gunakan Σ forecast sebagai acuan peninjauan, bukan angka pasti.")
