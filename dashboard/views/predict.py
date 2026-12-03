"""Prediksi dan Unggah: unggah CSV POS H-1, validasi, jalankan pipeline, simpan forecast D+1."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st
import plotly.graph_objects as go

from lib import auth, config, data, ui
from pipeline import archive, predict, validate

auth.require_admin()
ui.require_db()
ui.page_header("Prediksi dan Unggah", "Unggah CSV penjualan hari terakhir, validasi, lalu hitung forecast D+1 per menu")

end = data.data_end()
lm = data.live_meta()
c1, c2, c3 = st.columns(3)
c1.metric("Data terakhir di data warehouse", str(end.date()))
c2.metric("Forecast aktif untuk", lm["forecast_date"] if lm else str(data.forecast_d1().Date.iloc[0].date()) if data.forecast_d1() is not None else "-", # type: ignore
          "hasil unggahan" if lm else "keluaran 03_Analisis", delta_color="off")
c3.metric("Sumber cuaca D+1", (lm or {}).get("weather_source", "-"), "prakiraan tidak dimuat" if lm and not lm.get("weather") else None, delta_color="off")

st.subheader("1. Unggah berkas")
H1 = (pd.Timestamp.now(tz="Asia/Jakarta").normalize().tz_localize(None) - pd.Timedelta(days=1)).date()   # H-1 (zona WIB)
st.info(f"**Wajib:** unggah laporan **Ringkasan berdasarkan Produk** (atau Penjualan berdasarkan Produk) dengan periode **{H1:%d-%m-%Y}** saja, "
        f"yaitu kemarin, Prediksi untuk **{(H1 + pd.Timedelta(days=1)):%d-%m-%Y}** tidak dapat dijalankan tanpa berkas ini.")
with st.container(border=True):
    a, b = st.columns(2)
    sales_files = a.file_uploader("CSV Penjualan Berdasarkan Produk hari sebelumnya (WAJIB)", type="csv", accept_multiple_files=True, key="up_sales",
                                  help="Format yang dikenali: (1) Penjualan berdasarkan Produk, satu hari per berkas; (2) rincian transaksi dengan kolom " + ", ".join(validate.REQUIRED_POS))
    stock_file = b.file_uploader("CSV stok H-1 (opsional)", type="csv", key="up_stock",
                                 help="Hanya diperiksa tata letaknya. Stok tidak dipakai model karena ablation menunjukkan hasil netral.")
    use_api = st.checkbox("Ambil prakiraan cuaca dari Open-Meteo", value=True)
    arch_new = [e for e in archive.entries(set(data.products().product_name)) if archive.is_new(e, end)]
    use_arch = st.checkbox(f"Sertakan {len(arch_new)} berkas arsip baru dari Kelola Data (tanggal setelah {end.date()})", value=bool(arch_new),
                           disabled=not arch_new, help="Berguna bila ada hari yang terlewat. Jika satu tanggal ada di unggahan dan arsip, unggahan yang dipakai.")
    arch_files = arch_new if use_arch else []
    st.caption("Data pelanggan pada berkas dibaca hanya untuk menghitung porsi per menu; tidak disimpan ke data warehouse. "
           "Berkas unggahan disimpan lokal di folder runtime/uploads.")

if not sales_files and not arch_files:
    st.warning("Berkas Penjualan Berdasarkan Produk hari sebelumnya belum diunggah. Tombol prediksi aktif setelah berkas diunggah.")
if st.button("Validasi dan jalankan prediksi", type="primary", disabled=not (sales_files or arch_files)):
    if not (sales_files or arch_files):   # pengaman tambahan: unggahan wajib
        st.error("Unggah berkas Penjualan Berdasarkan Produk hari sebelumnya terlebih dahulu."); st.stop()
    known = set(data.products().product_name)
    frames, reports = [], []
    for e in arch_files:                  # arsip lebih dulu; unggahan baru menimpa tanggal yang sama
        reports.append((f"[arsip] {e['name']}", e["rep"])); frames.append(e["x"])
    for f in sales_files:
        raw = f.getvalue()
        try:
            x, rep = validate.parse_upload(raw, known)
        except Exception as e:
            x, rep = None, validate.Report(errors=[f"{f.name}: berkas tidak terbaca ({e})"])
        reports.append((f.name, rep))
        if x is not None:
            frames.append(x)
    st.subheader("2. Hasil validasi")
    for name, rep in reports:
        with st.container(border=True):
            st.markdown(f"**{name}**")
            for e in rep.errors: st.error(e)
            for w in rep.warnings: st.warning(w)
            if rep.ok:
                i = rep.info
                st.success(f"{i['baris_valid']:,} baris valid | " + (f"{i['struk']} struk | " if i.get('struk') else "") + f"{i['menu']} menu | {ui.num(i['porsi'], 0)} porsi | tanggal: "
                           + ", ".join(str(t) for t in i["tanggal"]))
    if stock_file is not None:
        sr = validate.check_stock(stock_file.getvalue())
        for e in sr.errors: st.error("Stok: " + e)
        for w in sr.warnings: st.warning("Stok: " + w)
        if sr.ok:
            i = sr.info
            st.success(f"Berkas stok terbaca: periode {i['periode']} | {i['produk']} produk | {i['hari']} hari. {i['catatan']}")
    if not frames or any(not r.ok for _, r in reports):
        st.stop()
    # Unggahan wajib: format Penjualan Berdasarkan Produk dan memuat tanggal H-1
    if not any(r.info.get("format") == "Penjualan berdasarkan Produk" for _, r in reports):
        st.error("Berkas yang diunggah bukan format **Penjualan Berdasarkan Produk**. Ekspor laporan Penjualan atau Ringkasan berdasarkan Produk dari kasir (periode H-1), lalu unggah ulang.")
        st.stop()
    tgl = {t for _, r in reports for t in r.info.get("tanggal", [])}
    if H1 not in tgl:
        st.error(f"Tidak ada berkas bertanggal H-1 ({H1:%d-%m-%Y}). Tanggal terbaca: " + ", ".join(sorted(str(t) for t in tgl))
                 + ". Unggah Penjualan Berdasarkan Produk hari sebelumnya.")
        st.stop()
    rows = archive.dedupe_by_date(frames)
    for f in sales_files:                 # simpan ke arsip (berkas dengan isi sama tidak digandakan)
        archive.save(f.name, f.getvalue())

    st.subheader("3. Prediksi")
    bar = st.progress(0.0, text="Memulai")
    try:
        fc, meta = predict.run(rows, use_weather_api=use_api, progress=lambda m, p: bar.progress(min(float(p), 1.0), text=m))
    except predict.PipelineError as e:
        bar.empty(); st.error(str(e)); st.stop()
    except Exception as e:
        bar.empty(); st.error(f"Pipeline gagal: {type(e).__name__}: {e}. Periksa tanggal dan format berkas, lalu coba lagi."); st.stop()
    bar.empty()
    predict.save(fc, meta)
    st.cache_data.clear()
    st.session_state["last_run"] = (fc, meta)

res = st.session_state.get("last_run")
if res:
    fc, meta = res
    st.success(f"Selesai: {meta['n_menu']} menu diprediksi untuk {meta['forecast_date']} dalam {meta['seconds']} detik. "
               f"Model {meta['champion']} (Tier A+B), Mean28 (Tier C)." + (f" {meta['n_fallback']} menu memakai Seasonal Naive (data latih kurang)." if meta["n_fallback"] else ""))
    if meta.get("gap_days", 0) > 0:
        st.warning(f"Ada {meta['gap_days']} hari tanpa data penjualan antara data warehouse dan unggahan. Hari itu dianggap tidak teramati, "
                   "sehingga lag 7, 14, dan 28 hari terisi nilai median dan akurasi forecast turun. Unggah hari yang terlewat untuk hasil terbaik.")
    if meta["weather_source"] != "Open-Meteo":
        st.warning("Cuaca memakai nilai terakhir (fallback) karena API tidak tersedia atau dimatikan; prediksi tetap berjalan.")
    k1, k2 = st.columns(2)
    k1.metric("Forecast Σ porsi", ui.num(fc.Forecast_Qty.sum(), 1))
    w = meta.get("weather")
    k2.metric("Prakiraan cuaca D+1", f"{w['temp']:.1f}°C" if w else "-", f"{w['cond']} · {w['rain']:.1f} mm" if w else "tidak tersedia", delta_color="off")
    top = fc.sort_values("Forecast_Qty", ascending=False).head(10)
    fig = go.Figure(go.Bar(x=top.Forecast_Qty, y=top.Product_Name, orientation="h", marker_color=config.COLORS["forecast"],
                           text=[ui.num(v, 1) for v in top.Forecast_Qty], textposition="auto"))
    fig.update_layout(yaxis=dict(autorange="reversed"))
    fig.update_xaxes(title="Forecast (porsi)"); fig.update_yaxes(title="Menu")
    ui.show_plot(fig, "up_top10", title="Top 10 menu", chart_title=f"10 menu dengan forecast porsi tertinggi untuk {meta['forecast_date']}")
    with st.expander("Prediksi seluruh menu", expanded=False):
        ui.show_df(fc.sort_values("Forecast_Qty", ascending=False).rename(columns={"Date": "Tanggal", "Product_Name": "Menu", "tier": "Tier", "model": "Model",
                                                                                   "Forecast_Qty": "Forecast (porsi)"}).round({"Forecast (porsi)": 1}))
        st.caption("Forecast = jumlah porsi yang diperkirakan terjual pada tanggal target. Grafik aktual vs prediksi tiap model: halaman Evaluasi Model, tab Aktual vs prediksi per model.")
    st.download_button("Unduh forecast D+1 (CSV)", fc.to_csv(index=False).encode("utf-8"), file_name=f"forecast_d1_{meta['forecast_date']}.csv", mime="text/csv")
    st.caption("Hasil ini otomatis dipakai halaman Overview dan Forecast Menu. Data warehouse tidak diubah.")

if lm or config.LIVE_FORECAST.exists():
    if st.button("Hapus hasil unggahan dan kembali ke keluaran analisis"):
        predict.clear(); st.cache_data.clear(); st.session_state.pop("last_run", None); st.rerun()
