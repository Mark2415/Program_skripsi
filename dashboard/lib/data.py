"""Lapisan data: semua pembacaan di-cache; basis data dibuka read-only."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing

import pandas as pd
import streamlit as st

from . import config

TTL = config.CACHE_TTL


def _connect() -> sqlite3.Connection:
    if not config.DB_PATH.exists():
        raise FileNotFoundError(f"Database tidak ditemukan: {config.DB_PATH}")
    try:                                    # buka read-only
        con = sqlite3.connect(f"file:{config.DB_PATH.as_posix()}?mode=ro", uri=True)
        con.execute("SELECT 1")
        return con
    except sqlite3.OperationalError:        # cadangan (mis. format URI jalur Windows)
        return sqlite3.connect(str(config.DB_PATH))


@st.cache_data(ttl=TTL, show_spinner=False)
def query(sql: str) -> pd.DataFrame:
    with closing(_connect()) as con:
        return pd.read_sql_query(sql, con)


def _csv(name: str, alt: tuple = (), **kw):
    for n in (name, *alt):
        p = config.OUT_DIR / n
        if p.exists():
            return pd.read_csv(p, **kw)
    return None


# ── Penjualan harian & kalender ──────────────────────────────
@st.cache_data(ttl=TTL, show_spinner=False)
def daily() -> pd.DataFrame:
    d = query("""SELECT d.date_key, d.full_date, d.is_weekend, d.is_holiday, d.holiday_name, d.is_joint_leave,
                        d.is_ramadan, d.is_payday, d.days_to_lebaran, d.days_after_lebaran, d.month, d.year,
                        s.total_net_sales, s.transaction_count, s.line_item_count, s.member_trans_count, s.has_sales
                 FROM Dim_Date d JOIN vw_daily_sales_summary s USING(date_key) ORDER BY d.date_key""")
    d["date"] = pd.to_datetime(d.full_date)
    d["dow"] = d.date.dt.dayofweek
    d["dow_name"] = d.dow.map(dict(enumerate(config.DOW_ID)))
    d["lebaran_window"] = ((d.days_to_lebaran.between(0, 3)) | (d.days_after_lebaran.between(0, 3))).astype(int)
    return d


@st.cache_data(ttl=TTL, show_spinner=False)
def weather() -> pd.DataFrame:
    w = query("""SELECT date_key, actual_temp_c, actual_rainfall_mm, actual_humidity_pct, actual_weather_cond,
                        forecast_temp_c, forecast_rainfall_mm, forecast_weather_cond FROM dim_weather_daily""")
    return daily().merge(w, on="date_key", how="left")


@st.cache_data(ttl=TTL, show_spinner=False)
def hour_heatmap() -> pd.DataFrame:
    h = query("""SELECT d.full_date, t.hour, COUNT(DISTINCT fs.receipt_id) AS n_receipt
                 FROM fact_sales fs JOIN Dim_Date d ON d.date_key = fs.date_key JOIN Dim_Time t ON t.time_key = fs.time_key
                 GROUP BY 1, 2""")
    h["dow"] = pd.to_datetime(h.full_date).dt.dayofweek
    return h


@st.cache_data(ttl=TTL, show_spinner=False)
def order_payment_mix() -> dict:
    o = query("""SELECT o.order_type_name AS nama, COUNT(DISTINCT f.receipt_id) AS receipt, ROUND(SUM(f.net_sales)) AS net_sales
                 FROM fact_sales f JOIN Dim_Order_Type o USING(order_type_id) GROUP BY 1 ORDER BY 2 DESC""")
    p = query("""SELECT p.payment_method AS nama, COUNT(DISTINCT f.receipt_id) AS receipt, ROUND(SUM(f.net_sales)) AS net_sales
                 FROM fact_sales f JOIN Dim_Payment p USING(payment_id) GROUP BY 1 ORDER BY 2 DESC""")
    return {"order": o, "payment": p}


# ── Menu ─────────────────────────────────────────────────────
@st.cache_data(ttl=TTL, show_spinner=False)
def products() -> pd.DataFrame:
    return query("""SELECT p.product_id, p.product_name, c.category_name, p.first_sale_date, p.last_sale_date, p.lifecycle_status
                    FROM Dim_Product p JOIN Dim_Product_Category c USING(category_id)""")


@st.cache_data(ttl=TTL, show_spinner="Memuat panel menu-hari ...")
def menu_panel() -> pd.DataFrame:
    """Qty per menu per hari (hanya hari buka dan dalam masa jual)."""
    m = query("""SELECT full_date, product_id, product_name, qty_sold FROM vw_product_daily_sales_long
                 WHERE day_has_sales = 1 AND is_available = 1""")
    m["date"] = pd.to_datetime(m.full_date)
    m = m.merge(products()[["product_id", "category_name"]], on="product_id", how="left")
    m["is_non_menu"] = m.category_name.isin(config.NON_MENU_CATEGORIES)
    return m.drop(columns="full_date")


@st.cache_data(ttl=TTL, show_spinner=False)
def raw_material_stockout() -> pd.DataFrame:
    """Rasio bahan baku (tak terpetakan ke menu, pernah bersaldo positif) berstatus saldo <= 0, per tanggal."""
    ids = query("""SELECT s.stock_product_id FROM dim_stock_product s JOIN fact_stock_daily f USING(stock_product_id)
                   WHERE s.product_id IS NULL GROUP BY 1 HAVING MAX(f.stock_available) > 0""").stock_product_id.tolist()
    if not ids:
        return pd.DataFrame(columns=["date", "rm_ratio", "n"])
    r = query(f"""SELECT d.full_date, AVG(CASE WHEN f.stock_available <= 0 THEN 1.0 ELSE 0 END) AS rm_ratio, COUNT(*) AS n
                  FROM fact_stock_daily f JOIN Dim_Date d USING(date_key)
                  WHERE f.stock_product_id IN ({','.join(map(str, ids))}) GROUP BY 1 ORDER BY 1""")
    r["date"] = pd.to_datetime(r.full_date)
    return r


# ── Keluaran model (03_Analisis.ipynb) ───────────────────────
@st.cache_data(ttl=TTL, show_spinner=False)
def forecast_extract():
    f = _csv("forecast_extract.csv", ("tableau_forecast_extract.csv",))
    if f is not None:
        f["Date"] = pd.to_datetime(f["Date"])
    return f


@st.cache_data(ttl=TTL, show_spinner=False)
def _forecast_d1_base():
    f = _csv("forecast_d1.csv")
    if f is not None:
        f["Date"] = pd.to_datetime(f["Date"])
    return f


def live_meta():
    """Metadata prediksi hasil unggah (None bila belum ada)."""
    if config.LIVE_META.exists():
        return json.loads(config.LIVE_META.read_text(encoding="utf-8"))
    return None


def forecast_d1():
    """Forecast D+1. Memakai hasil unggah (runtime) bila ada; jika tidak, keluaran 03_Analisis."""
    if config.LIVE_FORECAST.exists():
        f = pd.read_csv(config.LIVE_FORECAST)
        f["Date"] = pd.to_datetime(f["Date"])
        return f
    return _forecast_d1_base()


@st.cache_data(ttl=TTL, show_spinner=False)
def daily_by_member() -> pd.DataFrame:
    """Net Sales dan jumlah struk per tanggal untuk member (customer_key > 0, sama dengan member_trans_count pada
    vw_daily_sales_summary) dan non-member (customer_key = 0)."""
    return query("""SELECT date_key, CASE WHEN customer_key > 0 THEN 1 ELSE 0 END AS is_member,
                           ROUND(SUM(net_sales)) AS net_sales, COUNT(DISTINCT receipt_id) AS receipts
                    FROM fact_sales GROUP BY 1, 2""")


@st.cache_data(ttl=TTL, show_spinner=False)
def model_comparison():
    return _csv("model_comparison.csv")


@st.cache_data(ttl=TTL, show_spinner=False)
def ablation():
    return _csv("ablation_stok.csv")


@st.cache_data(ttl=TTL, show_spinner=False)
def metrics():
    return _csv("metrics_by_menu_fold_model.csv")


@st.cache_data(ttl=TTL, show_spinner=False)
def per_menu_summary():
    return _csv("evaluasi_per_menu_ringkas.csv")


@st.cache_data(ttl=TTL, show_spinner=False)
def per_menu_fold():
    return _csv("evaluasi_per_menu.csv")


@st.cache_data(ttl=TTL, show_spinner="Memuat prediksi backtest ...")
def backtest_predictions():
    """Prediksi backtest per menu, model, dan hari (rolling-origin): kolom product_id, fold, model, date, y_true, y_pred."""
    p = config.OUT_DIR / "backtest_predictions.csv"
    if not p.exists():
        return None
    b = pd.read_csv(p, usecols=["product_id", "fold", "model", "date", "y_true", "y_pred"],
                    dtype={"product_id": "int32", "fold": "int8", "model": "category", "y_true": "float32", "y_pred": "float32"})
    b["date"] = pd.to_datetime(b["date"])
    return b


@st.cache_data(ttl=TTL, show_spinner=False)
def summary_json():
    p = config.OUT_DIR / "analisis_summary.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


@st.cache_data(ttl=TTL, show_spinner=False)
def champion_meta():
    p = config.OUT_DIR / "champion_meta.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def data_end() -> pd.Timestamp:
    d = daily()
    return d.loc[d.has_sales == 1, "date"].max()


def menu_only(panel: pd.DataFrame) -> pd.DataFrame:
    return panel[~panel.is_non_menu]


def reference_totals(panel: pd.DataFrame, target_date: pd.Timestamp) -> dict:
    """Pembanding total porsi (hanya menu): rata-rata 28 hari buka terakhir dan hari-minggu yang sama."""
    tot = menu_only(panel).groupby("date").qty_sold.sum().sort_index()
    last28 = tot.tail(28)
    same = tot[tot.index.dayofweek == target_date.dayofweek].tail(4)
    return {"avg28": float(last28.mean()), "same_dow": same,
            "same_dow_avg": float(same.mean()) if len(same) else float("nan")}


def avg28_by_menu(panel: pd.DataFrame) -> pd.Series:
    end = panel.date.max()
    w = panel[panel.date > end - pd.Timedelta(days=28)]
    return w.groupby("product_name").qty_sold.mean()
