"""Kelola Data (khusus Admin): tambah data penjualan baru, periksa cakupan tanggal, kelola arsip unggahan."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import streamlit as st

from lib import auth, data, ui
from pipeline import archive, validate

auth.require_admin()
ui.require_db()
ui.page_header("Kelola Data", "Admin: tambah data penjualan baru, periksa tanggal yang belum terisi, dan kelola arsip unggahan")

end = data.data_end()
known = set(data.products().product_name)
today = pd.Timestamp.now(tz="Asia/Jakarta").normalize().tz_localize(None)
h1 = today - pd.Timedelta(days=1)
ents = archive.entries(known)
new = [e for e in ents if archive.is_new(e, end)]
miss = archive.missing_dates(new, end, h1) if h1 > end else []
lm = data.live_meta()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Data terakhir di data warehouse", str(end.date()))
c2.metric("Berkas arsip baru (setelah tanggal itu)", ui.num(len(new), 0), f"{len(ents)} berkas seluruhnya", delta_color="off")
c3.metric("Tanggal belum terisi sampai kemarin", f"{ui.num(len(miss), 0)} hari")
c4.metric("Forecast aktif untuk", lm["forecast_date"] if lm else "keluaran analisis", "hasil unggahan" if lm else None, delta_color="off")
if miss:
    st.warning("Tanggal belum ada di arsip: " + ", ".join(d.strftime("%d-%m-%Y") for d in miss[:14]) + (" ..." if len(miss) > 14 else "")
               + ". Hari yang terlewat dianggap tidak teramati sehingga akurasi forecast turun; unggah laporan hari tersebut.")
else:
    st.success("Tidak ada tanggal yang terlewat antara data warehouse dan kemarin.")

t1, t2, t3 = st.tabs(["Tambah data baru", "Arsip unggahan", "Pengguna"])

with t1:
    st.markdown("**Tambah data penjualan baru**")
    st.caption("Format: Penjualan atau Ringkasan berdasarkan Produk (satu hari per berkas) atau rincian transaksi. Berkas divalidasi lebih dulu, "
               "lalu disimpan ke arsip. Prediksi dijalankan di halaman **Prediksi dan Unggah**, yang ikut memakai berkas arsip baru.")
    for kind, msg in st.session_state.pop("mg_report", []):
        getattr(st, kind)(msg)
    up = st.file_uploader("Pilih satu atau beberapa berkas CSV", type="csv", accept_multiple_files=True, key="mg_up")
    if up and st.button("Validasi dan simpan ke arsip", type="primary"):
        report = []
        for f in up:
            raw = f.getvalue()
            try:
                x, rep = validate.parse_upload(raw, known)
            except Exception as e:
                x, rep = None, validate.Report(errors=[f"berkas tidak terbaca ({type(e).__name__})"])
            report += [("error", f"{f.name}: {m}") for m in rep.errors] + [("warning", f"{f.name}: {m}") for m in rep.warnings]
            if not rep.ok:
                continue
            i = rep.info
            tg = ", ".join(str(t) for t in i["tanggal"])
            if max(i["tanggal"]) <= end.date():
                report.append(("warning", f"{f.name}: tanggal {tg} sudah tercakup data warehouse (sampai {end.date()}); disimpan tetapi tidak dipakai prediksi."))
            _, fresh = archive.save(f.name, raw)
            report.append(("success", f"{f.name}: {i['baris_valid']:,} baris valid | {i['menu']} menu | {ui.num(i['porsi'], 0)} porsi | tanggal {tg}"
                                      + ("" if fresh else " | isi sama dengan berkas yang sudah ada, tidak disimpan ulang")))
        st.session_state["mg_report"] = report
        st.rerun()
    st.info("Menu yang belum ada di Dim_Product diabaikan sampai ditambahkan lewat ETL. Perubahan permanen pada data warehouse hanya lewat 01_ETL.ipynb.")

with t2:
    st.markdown("**Arsip unggahan**")
    if not ents:
        st.info("Arsip kosong.")
    else:
        rows = []
        for e in ents:
            i = e["rep"].info if e["rep"].ok else {}
            status = ("Tidak valid" if not e["rep"].ok else "Baru, dipakai prediksi" if archive.is_new(e, end) else "Sudah ada di data warehouse")
            rows.append({"Berkas": e["name"], "Disimpan": e["saved"], "Tanggal data": ", ".join(str(d) for d in e["dates"]) or "-",
                         "Format": i.get("format", "rincian transaksi" if e["rep"].ok else "-"), "Baris valid": ui.num(i.get("baris_valid"), 0),
                         "Jumlah porsi (porsi)": ui.num(i.get("porsi"), 0), "Ukuran (KB)": ui.num(e["size"] / 1024, 1), "Status": status})
        ui.show_df(pd.DataFrame(rows).iloc[::-1].reset_index(drop=True))
        labels = [f"{e['saved']} | {e['name']}" for e in ents]
        pick = st.selectbox("Pilih berkas", range(len(ents)), format_func=lambda k: labels[k], index=len(ents) - 1, key="mg_pick")
        e = ents[pick]
        a, b = st.columns([1, 2])
        a.download_button("Unduh berkas", e["path"].read_bytes(), file_name=e["name"], mime="text/csv")
        ok_del = b.checkbox("Saya yakin menghapus berkas ini dari arsip", key=f"mg_del_ok_{e['path'].name}")
        if b.button("Hapus berkas terpilih", disabled=not ok_del, key="mg_del"):
            archive.delete(e["path"]); st.cache_data.clear(); st.rerun()
    st.caption("Berkas bernama lama atau bertanggal sebelum data warehouse tidak dipakai prediksi; boleh dihapus untuk merapikan arsip.")

with t3:
    st.markdown("**Pengguna**")
    st.caption("Akun tersimpan di cafe.db pada tabel Dim_User, terpisah dari data penjualan. Pendaftaran mandiri selalu berperan User; hanya admin yang dapat menjadikan seseorang Admin.")
    us = auth.list_users()
    ui.show_df(pd.DataFrame([{"ID": u["user_id"], "Nama pengguna": u["username"], "Email": u["email"] or "-", "Nama lengkap": u["full_name"] or "-", "Peran": auth.ROLES[u["role"]],
                              "Status": "Aktif" if u["is_active"] else "Nonaktif", "Dibuat": u["created_at"], "Masuk terakhir": u["last_login_at"] or "-"} for u in us]))
    me = st.session_state.get("auth_user", "")
    pick = st.selectbox("Pilih akun", us, format_func=lambda u: f"{u['username']} ({auth.ROLES[u['role']]}, {'aktif' if u['is_active'] else 'nonaktif'})", key="us_pick")
    a, b, c = st.columns(3)
    nr = a.selectbox("Peran", list(auth.ROLES), index=list(auth.ROLES).index(pick["role"]), format_func=lambda r: auth.ROLES[r], key=f"us_role_{pick['user_id']}")
    na = b.selectbox("Status", ["Aktif", "Nonaktif"], index=0 if pick["is_active"] else 1, key=f"us_act_{pick['user_id']}")
    npw = c.text_input(f"Kata sandi baru (kosongkan bila tidak diubah; min. {auth.MIN_PW})", type="password", key=f"us_pw_{pick['user_id']}")
    if st.button("Simpan perubahan", type="primary", key="us_save"):
        ok, msg = auth.admin_update(pick["user_id"], role=nr if nr != pick["role"] else None, active=(na == "Aktif") if (na == "Aktif") != bool(pick["is_active"]) else None,
                                    new_password=npw or None, actor=me)
        (st.success if ok else st.error)(msg)
        if ok: st.rerun()
    ok_del = st.checkbox(f"Saya yakin menghapus akun {pick['username']}", key=f"us_delok_{pick['user_id']}")
    if st.button("Hapus akun", disabled=not ok_del or pick["username"] == me, key="us_del"):
        ok, msg = auth.admin_update(pick["user_id"], delete=True, actor=me)
        (st.success if ok else st.error)(msg)
        if ok: st.rerun()
    if pick["username"] == me:
        st.caption("Akun yang sedang dipakai tidak dapat dihapus.")
    if pick["username"] == auth.MASTER_USER:
        st.caption("Master account: hanya kata sandinya yang dapat diganti.")
    with st.expander("Aktivitas terakhir (daftar, masuk, keluar)"):
        ui.show_df(pd.DataFrame([{"Waktu": r["created_at"], "Pengguna": r["username"] or "-", "Kejadian": r["event"], "Berhasil": "ya" if r["success"] else "tidak"}
                                 for r in auth.recent_activity(50)]))
