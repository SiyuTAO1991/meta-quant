# -*- coding: utf-8 -*-
"""RL 数据加载：日线 + 分钟仿真。"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from app.database import execute_query
from app.utils import normalize_date


def load_stock_ohlcv(
    stock_code: str,
    start_date: str | None = None,
    end_date: str | None = None,
) -> pd.DataFrame:
    """从 trade_stock_daily 加载 OHLCV，索引为 trade_date。"""
    conditions = ["stock_code = %s"]
    params: list[Any] = [stock_code]
    if start_date:
        conditions.append("trade_date >= %s")
        params.append(normalize_date(start_date))
    if end_date:
        conditions.append("trade_date <= %s")
        params.append(normalize_date(end_date))

    sql = f"""
        SELECT trade_date, open_price, high_price, low_price, close_price, volume
        FROM trade_stock_daily
        WHERE {' AND '.join(conditions)}
        ORDER BY trade_date ASC
    """
    rows = execute_query(sql, params)
    if not rows:
        raise ValueError(f"没有找到 {stock_code} 的日线数据，请先采集行情")

    df = pd.DataFrame(rows)
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df = df.set_index("trade_date").sort_index()
    df = df.rename(
        columns={
            "open_price": "open",
            "high_price": "high",
            "low_price": "low",
            "close_price": "close",
        }
    )
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["open", "high", "low", "close"])
    df["volume"] = df["volume"].fillna(0.0)
    valid = (df["open"] > 0) & (df["high"] > 0) & (df["low"] > 0) & (df["close"] > 0)
    df = df.loc[valid]
    if df.empty:
        raise ValueError(f"{stock_code} 日线数据无效")
    return df[["open", "high", "low", "close", "volume"]]


def generate_intraday_data(daily_row: pd.Series | dict, num_steps: int = 48, seed: int | None = None) -> dict:
    """基于日线用 GBM 模拟盘中价格序列（拆单环境用）。"""
    if seed is not None:
        np.random.seed(seed)

    o = float(daily_row["open"])
    h = float(daily_row["high"])
    l = float(daily_row["low"])
    c = float(daily_row["close"])
    total_vol = float(daily_row.get("volume") or 0) or 1.0

    drift = (c / o) ** (1.0 / num_steps) - 1
    vol = (h - l) / o / np.sqrt(num_steps) * 0.5

    prices = [o]
    for _ in range(num_steps):
        shock = np.random.normal(0, 1)
        new_price = prices[-1] * (1 + drift + vol * shock)
        new_price = float(np.clip(new_price, l * 0.999, h * 1.001))
        prices.append(new_price)

    prices[-1] = c
    prices_arr = np.array(prices)

    x = np.linspace(0, 1, num_steps)
    vol_weights = 1.5 * (x - 0.5) ** 2 + 0.3
    vol_weights = vol_weights / vol_weights.sum()
    volumes = total_vol * vol_weights
    vwap = float(np.sum(prices_arr[1:] * volumes) / np.sum(volumes))

    return {"prices": prices_arr, "volumes": volumes, "vwap": vwap}
