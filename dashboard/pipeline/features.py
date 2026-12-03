"""Fitur per menu. Port dari 03_Analisis.ipynb (make_ctx dan make_features); semua suku target memakai shift >= 1."""
from __future__ import annotations

import numpy as np
import pandas as pd

from lib import config


def make_ctx(dates: pd.DatetimeIndex, cal: pd.DataFrame, wx: pd.DataFrame, tot_qty: pd.Series) -> pd.DataFrame:
    """Fitur tingkat kafe. cal: kolom date, is_holiday, is_joint_leave, is_ramadan, days_to_lebaran, days_after_lebaran.
    wx: indeks date, kolom rain, temp. tot_qty: total qty harian (NaN saat tutup)."""
    c = pd.DataFrame(index=dates)
    c["dow"] = c.index.dayofweek
    for d in range(7):
        c[f"dow_{d}"] = (c.dow == d).astype(int)
    c["is_weekend"] = (c.dow >= 5).astype(int)
    c["month"] = c.index.month
    c["is_payday"] = (c.index.day >= 25).astype(int)
    base = cal.set_index("date")
    for col in ["is_holiday", "is_joint_leave", "is_ramadan"]:
        c[col] = base[col].reindex(c.index).fillna(0).astype(int)
    for col in ["days_to_lebaran", "days_after_lebaran"]:
        c[col] = pd.to_numeric(base[col], errors="coerce").reindex(c.index).fillna(60).clip(upper=60)
    c["rain_lag1"] = wx["rain"].reindex(c.index).shift(1)
    c["temp_lag1"] = wx["temp"].reindex(c.index).shift(1)
    ts = tot_qty.reindex(c.index)
    c["tot_lag1"], c["tot_lag7"] = ts.shift(1), ts.shift(7)
    c["tot_roll7"] = ts.shift(1).rolling(7, min_periods=1).mean()
    c["rm_stockout_lag1"] = np.nan          # tidak dipakai Skenario A (hasil ablation: netral)
    return c


def make_features(y: pd.Series, first: pd.Timestamp, ctx: pd.DataFrame, promo: tuple[pd.Series, pd.Series]) -> pd.DataFrame:
    F = pd.DataFrame(index=y.index)
    ys = y.shift(1)
    for k in config.LAGS:
        F[f"lag_{k}"] = y.shift(k)
    for k in config.ROLLS:
        F[f"roll_mean_{k}"] = ys.rolling(k, min_periods=1).mean()
    F["roll_std_7"] = ys.rolling(7, min_periods=2).std()
    z = (y == 0).astype(float).where(y.notna())
    F["zero_ratio_28"] = z.shift(1).rolling(28, min_periods=1).mean()
    ar = np.arange(len(y))
    last = pd.Series(np.where(y.fillna(0) > 0, ar, np.nan), index=y.index).ffill().shift(1)
    F["days_since_launch"] = (y.index - first).days
    F["days_since_sale"] = (ar - last).fillna(F["days_since_launch"])
    F = F.join(ctx.reindex(y.index))
    F["promo_lag1"], F["promo_share_lag1"] = promo[0].shift(1), promo[1].shift(1)
    return F


def base_cols(F: pd.DataFrame) -> list[str]:
    return [c for c in F.columns if c not in ("stock_menu_lag1", "oos_menu_lag1", "rec_menu_lag1", "rm_stockout_lag1", "dow")]
