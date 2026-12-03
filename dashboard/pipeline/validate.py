"""Validasi dan pembacaan CSV POS mentah (format ekspor kasir, sama dengan 01_ETL.ipynb)."""
from __future__ import annotations

import io
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

REQUIRED_POS = ["No Receipt", "Tanggal Penjualan", "Nama Produk", "Qty produk", "Penjualan Kotor", "Diskon"]
OPTIONAL_POS = ["Status", "Kuantitas Tercancel", "Kategori Produk", "Penjualan Bersih"]
FFILL_COLS = ["No Receipt", "Tanggal Penjualan", "Waktu Penjualan", "Status", "Diskon"]   # kolom header struk (terisi di baris pertama)
STOCK_REQUIRED_ANY = ["Nama Produk", "Nama Bahan", "Produk"]
VOID_WORDS = ("void", "batal", "cancel")


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    info: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors


def _num(s: pd.Series) -> pd.Series:
    """Angka gaya Indonesia atau Inggris -> float."""
    t = s.astype(str).str.replace(r"[^\d,.\-]", "", regex=True)
    def conv(x: str) -> float:
        if not x or x in ("-", ".", ","):
            return np.nan
        if "," in x and "." in x:
            x = x.replace(".", "").replace(",", ".") if x.rfind(",") > x.rfind(".") else x.replace(",", "")
        elif "," in x:
            parts = x.split(",")
            x = x.replace(",", "") if len(parts[-1]) == 3 and len(parts) > 1 else x.replace(",", ".")
        elif x.count(".") > 1 or (x.count(".") == 1 and len(x.split(".")[-1]) == 3 and abs(float(x.replace(".", "") or 0)) >= 1000):
            x = x.replace(".", "")
        try:
            return float(x)
        except ValueError:
            return np.nan
    return t.map(conv)


def _text(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def read_pos(raw: bytes) -> pd.DataFrame:
    """Baca ekspor POS mentah. Baris pengantar (judul, periode, lokasi) sebelum header dilewati otomatis."""
    txt = _text(raw)
    lines = txt.splitlines()
    hdr = next((i for i, ln in enumerate(lines[:30]) if "No Receipt" in ln and "Nama Produk" in ln), None)
    if hdr is None:
        hdr = next((i for i, ln in enumerate(lines[:30]) if "No. Tanda Terima" in ln or "No Receipt" in ln), 0)
    df = pd.read_csv(io.StringIO("\n".join(lines[hdr:])), dtype=str, keep_default_na=False)
    df.columns = [c.strip() for c in df.columns]
    df = df.replace({"": np.nan})
    present = [c for c in FFILL_COLS if c in df.columns]
    df[present] = df[present].ffill()
    return df


def check_pos(df: pd.DataFrame, known_menus: set[str]) -> tuple[pd.DataFrame | None, Report]:
    """Kembalikan baris item bersih (date, product_name, qty, gross, discount) dan laporan validasi."""
    r = Report()
    miss = [c for c in REQUIRED_POS if c not in df.columns]
    if "No. Tanda Terima" in df.columns and "Nama Produk" not in df.columns:
        r.errors.append("Berkas ini ekspor ringkasan per struk (kolom: No. Tanda Terima, Jumlah Bersih, Total Penjualan) tanpa rincian produk. "
                        "Model memprediksi porsi per menu, jadi butuh ekspor yang memuat Nama Produk dan Qty produk "
                        "(format sama dengan berkas di folder transaksi ETL).")
        return None, r
    if miss:
        r.errors.append("Kolom wajib tidak ada: " + ", ".join(miss))
        return None, r
    x = pd.DataFrame({"receipt": df["No Receipt"], "product_name": df["Nama Produk"].str.strip(),
                      "qty": _num(df["Qty produk"]), "gross": _num(df["Penjualan Kotor"]), "disc": _num(df["Diskon"]).fillna(0)})
    x["date"] = pd.to_datetime(df["Tanggal Penjualan"], dayfirst=True, errors="coerce", format="mixed")
    n0 = len(x)
    bad_date = int(x.date.isna().sum())
    if bad_date:
        r.warnings.append(f"{bad_date} baris dengan tanggal tidak terbaca dibuang.")
    x = x[x.date.notna()]
    if "Status" in df.columns:
        st = df.loc[x.index, "Status"].fillna("").str.lower()
        void = st.str.contains("|".join(VOID_WORDS))
        if void.any():
            r.info["baris_void"] = int(void.sum())
        x = x[~void.reindex(x.index, fill_value=False)]
    if "Kuantitas Tercancel" in df.columns:
        x["qty"] = x.qty - _num(df.loc[x.index, "Kuantitas Tercancel"]).fillna(0)
    bad_q = int((x.qty.isna() | (x.qty <= 0)).sum())
    if bad_q:
        r.warnings.append(f"{bad_q} baris dengan qty kosong atau nol dibuang.")
    x = x[x.qty > 0]
    x["receipt"] = x.receipt.fillna("?")
    dup = int(x.duplicated(["receipt", "product_name", "qty", "gross"], keep=False).sum())
    if dup:
        r.warnings.append(f"{dup} baris tampak ganda (struk, produk, qty, nilai sama); dihitung apa adanya karena item identik dalam satu struk dapat valid.")
    unk = sorted(set(x.product_name) - known_menus)
    if unk:
        r.warnings.append(f"{len(unk)} menu tidak dikenal (tidak ada di Dim_Product) diabaikan: " + ", ".join(unk[:8]) + (" ..." if len(unk) > 8 else ""))
    x = x[x.product_name.isin(known_menus)]
    if x.empty:
        r.errors.append("Tidak ada baris valid setelah pembersihan.")
        return None, r
    x["date"] = x.date.dt.normalize()
    r.info.update(baris_awal=n0, baris_valid=len(x), tanggal=sorted(x.date.dt.date.unique()), struk=int(x.receipt.nunique()),
                  menu=int(x.product_name.nunique()), porsi=float(x.qty.sum()))
    return x.reset_index(drop=True), r


def check_stock(raw: bytes) -> Report:
    """Pemeriksaan berkas stok mentah (Ringkasan Pergerakan Stok). Stok tidak dipakai model (ablation netral),
    jadi hanya dibaca ringkasannya: periode, jumlah produk, dan konsistensi tata letak."""
    r = Report()
    try:
        txt = _text(raw)
        lines = txt.splitlines()
        meta = {}
        for ln in lines[:8]:
            if ln.lower().startswith("periode"):
                meta["periode"] = ln.split(",", 1)[1].strip().strip('"') if "," in ln else ""
        hdr = next((i for i, ln in enumerate(lines[:30]) if "nama produk" in ln.lower()), None)
        if hdr is None:
            r.errors.append("Baris header 'Nama produk' tidak ditemukan; ini bukan ekspor Ringkasan Pergerakan Stok.")
            return r
        df = pd.read_csv(io.StringIO("\n".join(lines[hdr:])), header=None, dtype=str, keep_default_na=False)
    except Exception as e:
        r.errors.append(f"Berkas stok tidak terbaca: {e}")
        return r
    row0, row1 = df.iloc[0].tolist(), df.iloc[1].tolist() if len(df) > 1 else []
    first_date = next((i for i, v in enumerate(row0) if str(v).strip() not in ("", "nan") and i >= 2 and str(v).strip().isdigit()), None)
    name_col = next((i for i, v in enumerate(row0) if str(v).strip().lower() == "nama produk"), 1)
    labels = [str(v).strip() for v in (df.iloc[1].tolist() if len(df) > 1 else []) if str(v).strip() and str(v).strip() not in ("Masuk", "Keluar")]
    body = df.iloc[3:] if len(df) > 3 else df.iloc[0:0]
    names = body.iloc[:, name_col].astype(str).str.strip()
    names = names[names != ""]
    r.info.update(periode=meta.get("periode", "-"), produk=int(names.nunique()), hari=len(labels), tahun_kolom=row0[first_date] if first_date else "-")
    if names.empty:
        r.errors.append("Tidak ada baris produk pada berkas stok.")
    if first_date is not None and first_date > 3:
        r.warnings.append("Kolom tanggal mulai lebih ke kanan dari biasa (tata letak bergeser seperti berkas 2608); tidak berpengaruh karena stok tidak dipakai model.")
    r.info["catatan"] = "Stok tidak dipakai model; berkas hanya diperiksa."
    return r


# ── Format "Penjualan berdasarkan Produk" (ringkasan per produk, satu hari per berkas) ──
def is_product_summary(raw: bytes) -> bool:
    head = "\n".join(_text(raw).splitlines()[:12]).lower()
    return "penjualan berdasarkan produk" in head or ("nama produk" in head and "qty produk" in head and "gross sales" in head)


def parse_product_summary(raw: bytes, known_menus: set[str]) -> tuple[pd.DataFrame | None, Report]:
    """Ekspor ringkasan per produk. Tanggal diambil dari baris Periode (harus satu hari).
    Baris menjorok (isi paket/bundel) dilewati: data warehouse juga hanya menghitung baris paketnya."""
    r = Report()
    lines = _text(raw).splitlines()
    per = next((ln for ln in lines[:8] if ln.lower().startswith("periode")), "")
    dates = pd.to_datetime(pd.Series(per.split(",", 1)[1].replace('"', "").split(" - ")) if "," in per else pd.Series([], dtype=str), errors="coerce") if per else []
    dates = [d for d in dates if pd.notna(d)] if len(dates) else []
    if not dates:
        r.errors.append("Baris 'Periode' tidak ditemukan atau tidak terbaca; tanggal berkas tidak diketahui.")
        return None, r
    d0, d1 = dates[0].normalize(), dates[-1].normalize()
    if d0 != d1:
        r.errors.append(f"Periode berkas {d0.date()} sampai {d1.date()} lebih dari satu hari. Ekspor per hari (satu berkas satu tanggal), "
                        "karena ringkasan per produk tidak memisahkan penjualan per tanggal.")
        return None, r
    hdr = next((i for i, ln in enumerate(lines[:30]) if ln.startswith("Nama Produk") and "Qty" in ln), None)
    if hdr is None:
        r.errors.append("Header tabel (Nama Produk, Qty Produk, Gross Sales, ...) tidak ditemukan.")
        return None, r
    df = pd.read_csv(io.StringIO("\n".join(lines[hdr:])), dtype=str, keep_default_na=False)
    df.columns = [c.strip() for c in df.columns]
    need = ["Nama Produk", "Qty Produk", "Gross Sales", "Diskon"]
    miss = [c for c in need if c not in df.columns]
    if miss:
        r.errors.append("Kolom tidak ada: " + ", ".join(miss)); return None, r
    raw_names = df["Nama Produk"].astype(str)
    skip_child = raw_names.str.match(r"^\s+")
    n_child = int(skip_child.sum())
    df = df[~skip_child & (raw_names.str.strip() != "") & (raw_names.str.strip().str.upper() != "TOTAL")]
    qty = _num(df["Qty Produk"]).fillna(0)
    if "Kuantitas Pengembalian" in df.columns:
        qty = qty - _num(df["Kuantitas Pengembalian"]).fillna(0)
    x = pd.DataFrame({"date": d0, "receipt": "?", "product_name": df["Nama Produk"].str.strip().values, "qty": qty.values,
                      "gross": _num(df["Gross Sales"]).fillna(0).values, "disc": _num(df["Diskon"]).fillna(0).values})
    x = x[x.qty > 0]
    if n_child:
        r.info["baris_isi_paket_dilewati"] = n_child
    unk = sorted(set(x.product_name) - known_menus)
    if unk:
        r.warnings.append(f"{len(unk)} menu tidak dikenal (tidak ada di Dim_Product) diabaikan: " + ", ".join(unk[:8]) + (" ..." if len(unk) > 8 else ""))
    x = x[x.product_name.isin(known_menus)]
    if x.empty:
        r.errors.append("Tidak ada baris valid setelah pembersihan."); return None, r
    tot_file = next((ln for ln in lines if ln.startswith("TOTAL")), "")
    r.info.update(baris_awal=len(df), baris_valid=len(x), tanggal=[d0.date()], struk=0, menu=int(x.product_name.nunique()), porsi=float(x.qty.sum()),
                  format="Penjualan berdasarkan Produk")
    if tot_file:
        try:
            t = float(tot_file.split(",")[3]); r.info["porsi_total_berkas"] = t
        except Exception:
            pass
    return x.reset_index(drop=True), r


def is_wide_summary(raw: bytes) -> bool:
    """Laporan 'Ringkasan berdasarkan Produk': kolom Lokasi, Kategori, Nama produk, lalu satu kolom per tanggal."""
    for ln in _text(raw).splitlines()[:12]:
        c = [x.strip().lower() for x in ln.split(",")]
        if len(c) > 3 and c[0] == "lokasi" and c[2] == "nama produk":
            return True
    return False


def parse_wide_summary(raw: bytes, known_menus: set[str]) -> tuple[pd.DataFrame | None, Report]:
    """Ringkasan berdasarkan Produk (satu atau beberapa hari). Tanggal = bulan pada baris Periode + angka hari di bawah header."""
    import csv
    r = Report()
    rows = list(csv.reader(io.StringIO(_text(raw))))
    per = next((x for x in rows[:8] if x and x[0].strip().lower().startswith("periode") and len(x) > 1), None)
    try:
        d_awal = pd.to_datetime(per[1].split(" - ")[0]).normalize()
    except Exception:
        r.errors.append("Baris 'Periode' tidak terbaca; tanggal berkas tidak diketahui."); return None, r
    hi = next(i for i, x in enumerate(rows[:12]) if len(x) > 3 and x[0].strip().lower() == "lokasi" and x[2].strip().lower() == "nama produk")
    day_cols = {j: int(v) for j, v in enumerate(rows[hi + 1]) if v.strip().isdigit()}
    if not day_cols:
        r.errors.append("Kolom tanggal tidak ditemukan di bawah header."); return None, r
    out = []
    for x in rows[hi + 2:]:
        if len(x) <= 2 or not x[2].strip() or x[2].strip().lower() == "total" or x[0].strip().lower().startswith("total"):
            continue
        for j, d in day_cols.items():
            try:
                q = float(x[j]) if j < len(x) and x[j].strip() else 0.0
            except ValueError:
                q = 0.0
            if q > 0:
                out.append({"date": d_awal.replace(day=d), "receipt": "?", "product_name": x[2].strip(), "qty": q, "gross": 0.0, "disc": 0.0})
    df = pd.DataFrame(out)
    if df.empty:
        r.errors.append("Tidak ada baris penjualan pada berkas."); return None, r
    unk = sorted(set(df.product_name) - known_menus)
    if unk:
        r.warnings.append(f"{len(unk)} menu tidak dikenal (tidak ada di Dim_Product) diabaikan: " + ", ".join(unk[:8]) + (" ..." if len(unk) > 8 else ""))
    df = df[df.product_name.isin(known_menus)]
    if df.empty:
        r.errors.append("Tidak ada baris valid setelah pembersihan."); return None, r
    r.info.update(baris_awal=len(out), baris_valid=len(df), tanggal=sorted({t.date() for t in df.date}), struk=0,
                  menu=int(df.product_name.nunique()), porsi=float(df.qty.sum()), format="Penjualan berdasarkan Produk")
    r.warnings.append("Format Ringkasan berdasarkan Produk tidak memuat nilai penjualan; fitur diskon/promo hari ini dianggap nol.")
    return df.reset_index(drop=True), r


def parse_upload(raw: bytes, known_menus: set[str]) -> tuple[pd.DataFrame | None, Report]:
    """Kenali format unggahan penjualan secara otomatis: ringkasan per produk atau rincian per struk."""
    if is_product_summary(raw):
        return parse_product_summary(raw, known_menus)
    if is_wide_summary(raw):
        return parse_wide_summary(raw, known_menus)
    head = _text(raw).lower()[:4000]
    if "ringkasan pergerakan" in head or ("nama produk" not in head and "no receipt" not in head):
        r = Report()
        r.errors.append("Berkas tidak dikenali. Yang diterima: laporan 'Ringkasan berdasarkan Produk' atau 'Penjualan berdasarkan Produk' "
                        "(periode H-1), atau 'Daftar Transaksi'.")
        return None, r
    try:
        df = read_pos(raw)
    except Exception as e:
        r = Report()
        r.errors.append(f"Berkas tidak terbaca sebagai ekspor POS ({type(e).__name__}). Pastikan laporan Penjualan berdasarkan Produk atau Daftar Transaksi.")
        return None, r
    return check_pos(df, known_menus)
