"""Pipeline prediksi D+1 dari unggahan: gabung ke deret menu (di memori), bangun fitur, latih ulang, prediksi.

Tidak mengubah data warehouse. Hasil ditulis ke runtime/forecast_d1_live.csv dan .json.
Model: champion dari champion_meta.json (default Ridge, alpha 300) untuk Tier A+B; Mean28 untuk Tier C;
Seasonal Naive bila data latih kurang dari 60 hari.
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from lib import config, data
from . import features, weather


class PipelineError(Exception):
    pass


def _make_model(name: str, params: dict):
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    if name == "Ridge":
        from sklearn.linear_model import Ridge
        return Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler()), ("m", Ridge(alpha=params.get("alpha", config.RIDGE_ALPHA)))])
    if name == "Random Forest":
        from sklearn.ensemble import RandomForestRegressor
        return Pipeline([("imp", SimpleImputer(strategy="median")),
                         ("m", RandomForestRegressor(n_estimators=200, max_depth=params.get("max_depth", 4), min_samples_leaf=params.get("min_samples_leaf", 15),
                                                     max_features=0.7, random_state=42, n_jobs=-1))])
    from xgboost import XGBRegressor
    return Pipeline([("imp", SimpleImputer(strategy="median")),
                     ("m", XGBRegressor(n_estimators=params.get("n_estimators", 150), max_depth=params.get("max_depth", 1), learning_rate=0.05,
                                        subsample=0.8, colsample_bytree=0.8, random_state=42, n_jobs=-1))])


def _load_context():
    cal = data.daily()[["date_key", "date", "is_holiday", "is_joint_leave", "is_ramadan", "days_to_lebaran", "days_after_lebaran", "has_sales"]]
    wxq = data.query("SELECT date_key, actual_temp_c, actual_rainfall_mm FROM dim_weather_daily")
    wx = wxq.merge(cal[["date_key", "date"]], on="date_key").set_index("date").rename(columns={"actual_temp_c": "temp", "actual_rainfall_mm": "rain"})[["temp", "rain"]]
    long = data.query("""SELECT full_date, product_id, qty_sold, day_has_sales, is_available FROM vw_product_daily_sales_long""")
    long["date"] = pd.to_datetime(long.full_date)
    promo = data.query("""SELECT d.full_date, f.product_id, SUM(f.qty) qty,
                                 SUM(CASE WHEN f.gross_sales > 0 AND f.discount_amount * 1.0 / f.gross_sales > %s THEN f.qty ELSE 0 END) qd
                          FROM fact_sales f JOIN Dim_Date d USING(date_key) GROUP BY 1, 2""" % config.PROMO_MIN_PCT)
    promo["date"] = pd.to_datetime(promo.full_date)
    return cal, wx, long, promo, data.products()


def run(rows: pd.DataFrame, use_weather_api: bool = True, progress=None) -> tuple[pd.DataFrame, dict]:
    """rows: baris item bersih (date, product_name, qty, gross, disc) dari validate.check_pos."""
    t0 = time.time()
    say = progress or (lambda *_: None)
    say("Memuat data warehouse", 0.05)
    cal, wx, long, promo, prod = _load_context()
    start, end = cal.date.min(), cal.loc[cal.has_sales == 1, "date"].max()
    old = rows[rows.date <= end]
    if len(old):
        d0, d1 = old.date.min().date(), old.date.max().date()
        rows = rows[rows.date > end]
        if rows.empty:
            raise PipelineError(f"Seluruh tanggal unggahan ({d0} sampai {d1}) sudah ada di data warehouse, yang berisi data sampai {end.date()}. "
                                f"Unggah penjualan setelah {end.date()} (mulai {(end + pd.Timedelta(days=1)).date()}).")
    ups = sorted(pd.to_datetime(rows.date.unique()))
    gap = max(0, (ups[0] - (end + pd.Timedelta(days=1))).days)
    inner_gaps = sum((y - x).days - 1 for x, y in zip(ups, ups[1:]))
    D = ups[-1]
    D1 = D + pd.Timedelta(days=1)
    idx_all = pd.date_range(start, D1, freq="D")

    name2id = prod.set_index("product_name").product_id.to_dict()
    id2name = prod.set_index("product_id").product_name.to_dict()
    cat = prod.set_index("product_id").category_name.to_dict()
    first = pd.to_datetime(prod.set_index("product_id").first_sale_date).to_dict()
    nonmenu = {p for p, c in cat.items() if c in config.NON_MENU_CATEGORIES}

    # ── deret qty per menu, hari terbuka, promo ──
    ok = long[(long.day_has_sales == 1) & (long.is_available == 1)]
    Y_raw = {p: g.set_index("date").qty_sold for p, g in ok.groupby("product_id")}
    promo_by = {p: g.set_index("date") for p, g in promo.groupby("product_id")}
    tot_qty = long[long.day_has_sales == 1].groupby("date").qty_sold.sum().reindex(idx_all)
    tot_qty = tot_qty.where(tot_qty.index.isin(cal.loc[cal.has_sales == 1, "date"]) | tot_qty.index.isin(ups))

    rows = rows.copy()
    rows["product_id"] = rows.product_name.map(name2id)
    rows["qd"] = np.where((rows.gross > 0) & (rows.disc / rows.gross.where(rows.gross > 0) > config.PROMO_MIN_PCT), rows.qty, 0.0)
    up_qty = rows.groupby(["date", "product_id"]).agg(qty=("qty", "sum"), qd=("qd", "sum")).reset_index()
    for u in ups:                                           # total harian dan hari terbuka dari unggahan
        tot_qty.loc[u] = float(rows[rows.date == u].qty.sum())
    active_ids = [p for p in prod.product_id if p not in nonmenu and p in Y_raw and Y_raw[p].index.max() >= end - pd.Timedelta(days=60)]
    for p in set(up_qty.product_id) - set(active_ids):
        if p not in nonmenu:
            active_ids.append(p)

    # ── cuaca ──
    wsrc, wd1 = "fallback", None
    wx = wx.copy()
    api = weather.fetch(past_days=max(2, (pd.Timestamp.now().normalize() - ups[0]).days + 1)) if use_weather_api else None
    if api:
        for t, v in api.items():
            if t in ups:
                wx.loc[t, ["temp", "rain"]] = [v["temp"], v["rain"]]
        wd1 = api.get(D1)
        wsrc = "Open-Meteo" if wd1 else "fallback"
    for u in ups:                                           # fallback: bawa nilai terakhir bila cuaca hari D tidak ada
        if u not in wx.index or wx.loc[u].isna().any():
            wx.loc[u, ["temp", "rain"]] = [wx.temp.dropna().iloc[-1], wx.rain.dropna().iloc[-1]]
            wsrc = "fallback"

    # ── tier ──
    tot_all = {p: float(Y_raw[p].sum()) if p in Y_raw else 0.0 for p in active_ids}
    for _, r in up_qty.iterrows():
        tot_all[r.product_id] = tot_all.get(r.product_id, 0.0) + float(r.qty)
    tier = {p: ("A" if q > config.TIER_A_MIN_QTY else "B" if q > config.TIER_B_MIN_QTY else "C") for p, q in tot_all.items()}

    meta0 = data.champion_meta() or {}
    champ = meta0.get("champion", "Ridge")
    params = (meta0.get("params") or {}).get(champ, {"alpha": config.RIDGE_ALPHA})
    ctx = features.make_ctx(idx_all, cal, wx, tot_qty)

    out, n_fallback = [], 0
    for i, p in enumerate(active_ids):
        if progress and i % 10 == 0:
            say(f"Melatih dan memprediksi menu {i + 1} dari {len(active_ids)}", 0.2 + 0.7 * i / len(active_ids))
        f0 = pd.Timestamp(first.get(p) or Y_raw[p].index.min())
        idx = pd.date_range(f0, D1, freq="D")
        y = Y_raw.get(p, pd.Series(dtype=float)).reindex(idx)
        for u in ups:                                       # tindih nilai hari unggahan
            if u in idx:
                q = up_qty[(up_qty.date == u) & (up_qty.product_id == p)].qty
                y.loc[u] = float(q.iloc[0]) if len(q) else 0.0
        pg = promo_by.get(p)
        pa = pd.Series(np.nan, index=idx); ps = pd.Series(np.nan, index=idx)
        if pg is not None:
            sh = (pg.qd / pg.qty.replace(0, np.nan)).reindex(idx); pa = (pg.qd > 0).astype(float).reindex(idx); ps = sh
        for u in ups:
            q = up_qty[(up_qty.date == u) & (up_qty.product_id == p)]
            if u in idx and len(q):
                pa.loc[u] = float(q.qd.iloc[0] > 0); ps.loc[u] = float(q.qd.iloc[0] / q.qty.iloc[0])
        if D1 not in y.index:
            continue
        F = features.make_features(y, f0, ctx, (pa, ps))
        cols = meta0.get("features") or features.base_cols(F)
        cols = [c for c in cols if c in F.columns]
        name = champ if tier[p] in ("A", "B") else "Mean28"
        val = None
        if name in ("Ridge", "Random Forest", "Gradient Boosting"):
            tr = y.notna() & (F.days_since_launch >= config.MIN_HISTORY_DAYS) & (y.index < D1)
            if tr.sum() >= config.MIN_TRAIN_DAYS:
                mdl = _make_model(name, params).fit(F.loc[tr, cols], y[tr])
                val = float(max(0.0, mdl.predict(F.loc[[D1], cols])[0]))
        elif name == "Mean28":
            v = F.loc[D1, "roll_mean_28"]
            val = None if pd.isna(v) else float(max(0.0, v))
        if val is None:
            n_fallback += 1; name = "Seasonal Naive"
            v = y.shift(7).get(D1)
            if pd.isna(v):
                v = y.ffill().iloc[-2] if len(y) > 1 else 0.0
            val = float(max(0.0, v))
        out.append((D1, id2name[p], val, tier[p], name))
    fc = pd.DataFrame(out, columns=["Date", "Product_Name", "Forecast_Qty", "tier", "model"])
    skipped = int(len(active_ids) - len(fc))
    meta = {"skipped_not_launched": skipped, "forecast_date": str(D1.date()), "trained_through": str(D.date()), "uploaded_dates": [str(u.date()) for u in ups],
            "champion": champ, "n_menu": int(len(fc)), "n_fallback": int(n_fallback), "gap_days": int(gap + inner_gaps), "weather_source": wsrc,
            "weather": ({"temp": wd1["temp"], "rain": wd1["rain"], "cond": wd1["cond"]} if wd1 else None),
            "seconds": round(time.time() - t0, 1), "created": pd.Timestamp.now().isoformat(timespec="seconds")}
    return fc, meta


def save(fc: pd.DataFrame, meta: dict) -> None:
    config.RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    fc.to_csv(config.LIVE_FORECAST, index=False)
    config.LIVE_META.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def clear() -> None:
    for p in (config.LIVE_FORECAST, config.LIVE_META):
        if p.exists():
            p.unlink()
