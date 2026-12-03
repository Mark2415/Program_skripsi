"""View 5 — Evaluasi Model: perbandingan model (rolling-origin), ablation stok, win count, MASE per tier dan per menu."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go

from lib import config, data, ui

ui.require_db()
ui.page_header("Evaluasi Model", "Perbandingan model pada rolling-origin (5 fold x 30 hari), ablation stok, dan hasil per menu")

comp, abl, M = data.model_comparison(), data.ablation(), data.metrics()
pmf, summ, prod = data.per_menu_fold(), data.summary_json(), data.products()
if not ui.need(comp, "model_comparison.csv"):
    st.stop()
comp = comp.rename(columns={comp.columns[0]: "model"})
meta = data.champion_meta() or {}
champ = meta.get("champion") or comp.sort_values("MASE").iloc[0].model
sn = comp[comp.model == "Seasonal Naive"].MASE.iloc[0] if (comp.model == "Seasonal Naive").any() else np.nan
cm = comp[comp.model == champ].iloc[0]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Champion global", champ, "Tier A+B", delta_color="off")
c2.metric("MASE champion", ui.num(cm.MASE, 3))
c3.metric("Selisih vs Seasonal Naive", ui.pct((cm.MASE / sn - 1) * 100) if not np.isnan(sn) else "-", "negatif = lebih baik", delta_color="off")
nmf = int(len(pmf)) if pmf is not None else None
c4.metric("Menu-fold dibandingkan", ui.num(nmf, 0) if nmf else "-", f"{pmf.product_id.nunique()} menu" if pmf is not None and "product_id" in pmf else None, delta_color="off")
st.caption("MASE memakai skala selisih lag-7 pada data latih; nilai di bawah 1 berarti lebih baik daripada prediksi naive musiman data latih. "
           "Semua model dibandingkan pada menu-fold yang sama.")

t1, t2, t3, t4, t5 = st.tabs(["Perbandingan model", "Total harian dan ablation", "Win count dan tier", "Per menu", "Aktual vs prediksi per model"])
with t1:
    # ── Perbandingan model ───────────────────────────────────────
    st.markdown("**"+"Perbandingan model (rolling-origin, rata-rata menu)"+"**")
    left, right = st.columns([1.15, 1])
    with left:
        t = comp.sort_values("MASE").copy()
        show = pd.DataFrame({"Model": t.model, "MASE (rasio, tanpa satuan)": t.MASE.map(lambda v: ui.num(v, 3)),
                             "sMAPE (%)": t["sMAPE_%"].map(lambda v: ui.num(v, 1)) if "sMAPE_%" in t else "-",
                             "MAE (porsi per hari)": t.MAE.map(lambda v: ui.num(v, 3)) if "MAE" in t else "-",
                             "RMSE (porsi per hari)": t.RMSE.map(lambda v: ui.num(v, 3)) if "RMSE" in t else "-",
                             "Selisih vs Seasonal Naive (%)": t["selisih_vs_SNaive_%"].map(lambda v: ui.pct(v)) if "selisih_vs_SNaive_%" in t else "-"})
        ui.show_df(show)
        st.caption("sMAPE model ML lebih tinggi dari baseline pada menu jarang (banyak hari nol); gunakan MASE dan WAPE sebagai ukuran utama.")
    with right:
        t = comp.sort_values("MASE")
        fig = go.Figure(go.Bar(x=t.MASE, y=t.model, orientation="h", marker_color=[config.COLORS["forecast"] if m == champ else config.COLORS["muted"] for m in t.model],
                               text=[ui.num(v, 3) for v in t.MASE], textposition="auto"))
        fig.add_vline(x=1, line_dash="dot", line_color="#94a3b8")
        fig.update_layout(yaxis=dict(autorange="reversed"), xaxis_title="MASE (rasio, lebih kecil lebih baik)", yaxis_title="Model")
        ui.show_plot(fig, "ev_mase", title="MASE per model", chart_title="MASE rata-rata per model (garis putus-putus: 1 = setara naive musiman)")

with t2:
    # ── Total harian ─────────────────────────────────────────────
    te = (summ or {}).get("total_eval")
    if te:
        st.markdown("**"+"Evaluasi total harian (Σ menu Tier A+B)"+"**")
        rows = [{"Model": m, "WAPE total (%)": v.get("WAPE_total"), "Bias total (%)": v.get("bias_total")} for m, v in te.items()]
        d = pd.DataFrame(rows)
        ui.show_df(d.assign(**{"WAPE total (%)": d["WAPE total (%)"].map(lambda v: ui.num(v, 2)), "Bias total (%)": d["Bias total (%)"].map(lambda v: ui.pct(v))}))
        st.caption("Bias positif berarti total prediksi lebih tinggi dari aktual.")

    # ── Ablation stok ────────────────────────────────────────────
    st.markdown("**"+"Ablation stok"+"**")
    if abl is None:
        st.info("Berkas ablation_stok.csv belum tersedia.")
    else:
        abl = abl.rename(columns={abl.columns[0]: "skenario"})
        a1, a2 = st.columns([1, 1.2])
        with a1:
            ta = abl.copy()
            ui.show_df(pd.DataFrame({"Skenario": ta.skenario, "MASE (rasio, tanpa satuan)": ta.MASE.map(lambda v: ui.num(v, 4)),
                                     "Selisih vs skenario A (%)": ta["selisih_vs_A_%"].map(lambda v: ui.pct(v, 2)), "Verdict": ta.verdict}))
            st.caption("Aturan: selisih absolut di bawah 1% dianggap netral. Bila stok tidak membantu, nilainya tetap disimpan di data warehouse dan EDA, bukan di model.")
        with a2:
            lo, hi = abl.MASE.min(), abl.MASE.max()
            pad = max((hi - lo) * 1.5, 0.002)
            fig = go.Figure(go.Bar(x=[s.split(":")[0] for s in abl.skenario], y=abl.MASE, marker_color=config.COLORS["accent"],
                                   text=[ui.num(v, 4) for v in abl.MASE], textposition="outside"))
            fig.update_yaxes(range=[lo - pad, hi + pad], title="MASE (rasio)"); fig.update_xaxes(title="Skenario")
            ui.show_plot(fig, "ev_abl", title="Ablation stok", chart_title="MASE menurut skenario fitur stok")

with t3:
    # ── Win count dan tier ───────────────────────────────────────
    b1, b2 = st.columns(2)
    with b1:
        st.markdown("**"+"Win count (model terbaik per menu-fold)"+"**")
        if pmf is not None and "Best_Model" in pmf:
            wc = pmf.Best_Model.value_counts()
            fig = go.Figure(go.Bar(x=wc.values, y=wc.index, orientation="h", marker_color=config.COLORS["backtest"], text=wc.values, textposition="auto"))
            fig.update_layout(yaxis=dict(autorange="reversed"), xaxis_title="Jumlah menu-fold (kali menang)", yaxis_title="Model")
            ui.show_plot(fig, "ev_win", title="Win count", chart_title="Jumlah menu-fold di mana model menjadi yang terbaik")
        else:
            st.info("Berkas evaluasi_per_menu.csv belum tersedia.")
    with b2:
        st.markdown("**"+f"MASE {champ} per tier"+"**")
        if M is not None and "tier" in M:
            mt = M[(M.model == champ) & M.mase.notna()].groupby("tier").mase.agg(["mean", "count"]).reset_index()
            for nm, label in (("Mean28", "Tier C (Mean28)"),):
                c = M[(M.model == nm) & M.mase.notna()]
                if len(c): mt = pd.concat([mt, pd.DataFrame([{"tier": "C (Mean28)", "mean": c.mase.mean(), "count": len(c)}])], ignore_index=True)
            mt = mt[mt.tier != "C"]
            fig = go.Figure(go.Bar(x="Tier " + mt.tier.astype(str), y=mt["mean"], marker_color=config.COLORS["accent"],
                                   text=[f"{ui.num(v, 3)} (n={int(n)})" for v, n in zip(mt["mean"], mt["count"])], textposition="outside"))
            fig.update_yaxes(title="MASE (rasio)", rangemode="tozero"); fig.update_xaxes(title="Tier menu (n = jumlah menu-fold)")
            ui.show_plot(fig, "ev_tier", title="MASE per tier", chart_title=f"MASE {champ} menurut tier menu")
        else:
            st.info("Berkas metrics_by_menu_fold_model.csv belum tersedia.")

with t4:
    # ── Per menu ─────────────────────────────────────────────────
    st.markdown("**"+"Perbandingan per menu"+"**")
    if pmf is None or "product_id" not in pmf:
        st.info("Berkas evaluasi_per_menu.csv belum tersedia.")
        st.stop()
    names = prod.set_index("product_id")[["product_name", "category_name"]]
    mcols = [c for c in pmf.columns if c not in ("product_id", "fold", "Best_Model", "Best_MASE")]
    agg = pmf.groupby("product_id")[mcols].mean()
    agg["Best_Model"] = agg[mcols].idxmin(axis=1); agg["Best_MASE"] = agg[mcols].min(axis=1)
    agg = agg.join(names).reset_index()
    f1, f2 = st.columns([1, 1.5])
    cats = ["Semua kategori"] + sorted(agg.category_name.dropna().unique())
    cat = f1.selectbox("Kategori", cats, key="ev_cat")
    pool = agg if cat == cats[0] else agg[agg.category_name == cat]
    menu = f2.selectbox("Product Name", ["Semua menu"] + sorted(pool.product_name.dropna().tolist()), key="ev_menu")
    view = pool if menu == "Semua menu" else pool[pool.product_name == menu]
    tab = view[["product_name", "category_name", "Best_Model", "Best_MASE"] + mcols].sort_values("Best_MASE")
    tab = tab.rename(columns={"product_name": "Menu", "category_name": "Kategori", "Best_Model": "Model terbaik", "Best_MASE": "MASE terbaik"})
    for c in mcols + ["MASE terbaik"]:
        tab[c] = tab[c].map(lambda v: ui.num(v, 3))
    tab = tab.rename(columns={**{c: f"{c} (MASE)" for c in mcols}, "MASE terbaik": "MASE terbaik (rasio)"})
    ui.show_df(tab)
    st.caption("Nilai adalah rata-rata MASE lintas fold untuk menu yang sama. Pemilihan model per menu (Section 6.9) berbasis walk-forward belum dibangun; "
               "kolom 'Model terbaik' bersifat evaluasi retrospektif, bukan aturan pemilihan model produksi.")


with t5:
    # ── Aktual vs prediksi per model (backtest rolling-origin) ───
    st.markdown("**"+"Grafik aktual vs prediksi untuk setiap model (backtest)"+"**")
    bp = data.backtest_predictions()
    if bp is None:
        st.info("Berkas backtest_predictions.csv belum tersedia. Jalankan 03_Analisis.ipynb sampai selesai.")
        st.stop()
    order = [m for m in comp.sort_values("MASE").model if m in set(bp.model.astype(str))] + [m for m in sorted(set(bp.model.astype(str))) if m not in set(comp.model)]
    pname = prod.set_index("product_id").product_name
    a1, a2 = st.columns([1.5, 1])
    chosen = a1.multiselect("Model yang ditampilkan", order, default=[m for m in (champ, "Seasonal Naive", "Naive") if m in order], key="ap_models")
    pool_ids = sorted(bp.product_id.unique(), key=lambda i: str(pname.get(i, i)))
    menu_opts = ["Semua menu (total harian)"] + [pname.get(i, str(i)) for i in pool_ids]
    pick = a2.selectbox("Menu", menu_opts, key="ap_menu")
    if not chosen:
        st.info("Pilih minimal satu model.")
        st.stop()
    sub_bp = bp[bp.model.astype(str).isin(chosen)]
    if pick == menu_opts[0]:
        ids = set.intersection(*[set(sub_bp[sub_bp.model.astype(str) == m].product_id) for m in chosen])
        scope = f"total {len(ids)} menu yang diprediksi oleh semua model terpilih"
    else:
        ids = {i for i in pool_ids if pname.get(i, str(i)) == pick}
        scope = f"menu {pick}"
    sub_bp = sub_bp[sub_bp.product_id.isin(ids)]
    if sub_bp.empty:
        st.warning("Tidak ada prediksi backtest untuk kombinasi ini (model Tier C seperti Mean28 dan SBA hanya mencakup menu jarang laku).")
        st.stop()
    day = (sub_bp.assign(model=sub_bp.model.astype(str)).groupby(["model", "date"], as_index=False)
           .agg(aktual=("y_true", "sum"), prediksi=("y_pred", "sum")).sort_values("date"))
    palette = ["#2563eb", "#dc2626", "#0f766e", "#d97706", "#7c3aed", "#db2777", "#0891b2", "#65a30d"]
    colors = {m: palette[i % len(palette)] for i, m in enumerate(order)}

    # metrik per model pada deret yang sama dengan grafik
    mrows = []
    for m in chosen:
        g = day[day.model == m]
        if g.empty:
            continue
        e = g.prediksi - g.aktual
        mrows.append({"Model": m, "Jumlah hari": ui.num(len(g), 0), "MAE (porsi per hari)": ui.num(e.abs().mean(), 2),
                      "RMSE (porsi per hari)": ui.num(float(np.sqrt((e ** 2).mean())), 2),
                      "WAPE (%)": ui.num(e.abs().sum() / g.aktual.sum() * 100 if g.aktual.sum() else np.nan, 1),
                      "Bias (%)": ui.pct((g.prediksi.sum() / g.aktual.sum() - 1) * 100) if g.aktual.sum() else "-"})
    ui.show_df(pd.DataFrame(mrows))
    st.caption(f"Cakupan: {scope}; jendela uji {day.date.min().date()} sampai {day.date.max().date()} (rolling-origin, 5 fold x 30 hari). "
               "Satuan = porsi per hari. WAPE = jumlah selisih mutlak / jumlah aktual; bias positif = prediksi lebih tinggi dari aktual. "
               "Metrik dihitung pada total harian (bukan per menu-fold), jadi berbeda dari MASE pada tab lain.")

    # 1) semua model dalam satu diagram
    fig = go.Figure()
    act = day[day.model == chosen[0]]
    fig.add_trace(go.Scatter(x=act.date, y=act.aktual, name="Aktual", mode="lines", line=dict(color=config.COLORS["actual"], width=3)))
    for m in chosen:
        g = day[day.model == m]
        fig.add_trace(go.Scatter(x=g.date, y=g.prediksi, name=m, mode="lines", line=dict(color=colors[m], width=1.6, dash="dot" if m != champ else "solid")))
    fig.update_xaxes(title="Tanggal"); fig.update_yaxes(title="Jumlah porsi per hari", rangemode="tozero")
    ui.show_plot(fig, "ev_ap_all", height=ui.CHART_H_WIDE, title="Aktual vs prediksi",
                 chart_title=f"Aktual vs prediksi semua model terpilih: {scope}")

    # 2) satu diagram per model
    st.markdown("**"+"Satu diagram per model"+"**")
    cols = st.columns(2)
    for i, m in enumerate(chosen):
        g = day[day.model == m]
        f = go.Figure()
        f.add_trace(go.Scatter(x=g.date, y=g.aktual, name="Aktual", mode="lines", line=dict(color=config.COLORS["actual"], width=2.5)))
        f.add_trace(go.Scatter(x=g.date, y=g.prediksi, name=f"Prediksi {m}", mode="lines", line=dict(color=colors[m], width=2)))
        f.update_xaxes(title="Tanggal"); f.update_yaxes(title="Jumlah porsi per hari", rangemode="tozero")
        with cols[i % 2]:
            ui.show_plot(f, f"ev_ap_{i}", title=f"Aktual vs prediksi {m}", chart_title=f"Aktual vs prediksi: {m}")
