# -*- coding: utf-8 -*-
"""研报一致预期采集（同花顺）。"""
from __future__ import annotations

from datetime import datetime

import akshare as ak
from loguru import logger

from app.config import get_settings
from app.database import execute_update


def _safe_float(val):
    if val is None:
        return None
    text = str(val).strip().replace(",", "")
    if text in ("", "-", "--", "None", "nan", "NaN", "null"):
        return None
    try:
        num = float(text)
    except (TypeError, ValueError):
        return None
    return num if num == num else None


def _safe_int(val) -> int:
    num = _safe_float(val)
    return int(num) if num is not None else 0


def _col(df, *names):
    for name in names:
        if name in df.columns:
            return name
    return None


def run_report_crawl(
    stock_codes: list[str] | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    settings = get_settings()
    codes = stock_codes or settings.default_stocks
    saved = 0
    skipped = 0
    failed = 0
    today = datetime.now().strftime("%Y-%m-%d")

    for i, code in enumerate(codes, 1):
        symbol = code.split(".")[0]
        try:
            df = ak.stock_profit_forecast_ths(symbol=symbol, indicator="预测年报每股收益")
        except Exception as e:
            failed += 1
            logger.warning(f"report crawl {code}: {e}")
            continue
        if df is None or len(df) == 0:
            skipped += 1
            continue

        year_col = _col(df, "year", "年度")
        count_col = _col(df, "analyst_count", "预测机构数")
        mean_col = _col(df, "mean_val", "均值")
        if not mean_col:
            skipped += 1
            continue

        work = df.copy()
        if year_col:
            work["_year"] = work[year_col].astype(str)
            work = work.sort_values("_year")
        eps_current = _safe_float(work.iloc[0][mean_col])
        eps_next = _safe_float(work.iloc[1][mean_col]) if len(work) > 1 else None
        if eps_current is None and eps_next is None:
            skipped += 1
            continue
        analyst_count = _safe_int(work.iloc[0][count_col]) if count_col else 0
        try:
            execute_update(
                """
                INSERT INTO trade_report_consensus
                (stock_code, broker, report_date, eps_forecast_current, eps_forecast_next, source_file)
                VALUES (%s, %s, %s, %s, %s, 'ths_consensus')
                ON DUPLICATE KEY UPDATE
                eps_forecast_current=VALUES(eps_forecast_current),
                eps_forecast_next=VALUES(eps_forecast_next),
                broker=VALUES(broker)
                """,
                (code, f"一致预期({analyst_count}家)", today, eps_current, eps_next),
            )
            saved += 1
        except Exception as e:
            failed += 1
            logger.warning(f"report save {code}: {e}")
        if i % 200 == 0 or i == len(codes):
            logger.info(
                f"report progress {i}/{len(codes)} saved={saved} skipped={skipped} failed={failed}"
            )
    return {
        "rows": saved,
        "message": (
            f"range={start_date or '-'}~{end_date or '-'}, "
            f"saved={saved}, skipped={skipped}, failed={failed}"
        ),
    }
