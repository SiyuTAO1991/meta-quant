# -*- coding: utf-8 -*-
"""研报一致预期采集（同花顺）。"""
from __future__ import annotations

from datetime import datetime

import akshare as ak
from loguru import logger

from app.config import get_settings
from app.database import execute_update


def _to_float(value) -> float | None:
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    if not text or text in {"-", "--", "None", "nan", "NaN", "null"}:
        return None
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def _to_int(value, default: int = 0) -> int:
    number = _to_float(value)
    if number is None:
        return default
    return int(number)


def run_report_crawl(
    stock_codes: list[str] | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    settings = get_settings()
    codes = stock_codes or settings.default_stocks
    saved = 0
    today = datetime.now().strftime("%Y-%m-%d")

    for code in codes:
        symbol = code.split(".")[0]
        try:
            df = ak.stock_profit_forecast_ths(symbol=symbol, indicator="预测年报每股收益")
        except Exception as e:
            logger.warning(f"report crawl {code}: {e}")
            continue
        if df is None or len(df) == 0:
            continue
        try:
            df.columns = ["year", "analyst_count", "min_val", "mean_val", "max_val", "industry_avg"]
        except Exception:
            pass
        try:
            mean_col = "mean_val" if "mean_val" in df.columns else ("均值" if "均值" in df.columns else None)
            count_col = (
                "analyst_count"
                if "analyst_count" in df.columns
                else ("预测机构数" if "预测机构数" in df.columns else None)
            )
            eps_current = _to_float(df.iloc[0][mean_col]) if mean_col else None
            eps_next = _to_float(df.iloc[1][mean_col]) if mean_col and len(df) > 1 else None
            if eps_current is None and eps_next is None:
                logger.info(f"report crawl {code}: empty consensus, skip")
                continue
            analyst_count = _to_int(df.iloc[0][count_col] if count_col else 0)
            execute_update(
                """
                INSERT INTO trade_report_consensus
                (stock_code, broker, report_date, eps_forecast_current, eps_forecast_next, source_file)
                VALUES (%s, %s, %s, %s, %s, 'ths_consensus')
                ON DUPLICATE KEY UPDATE
                eps_forecast_current=VALUES(eps_forecast_current),
                eps_forecast_next=VALUES(eps_forecast_next)
                """,
                (code, f"一致预期({analyst_count}家)", today, eps_current, eps_next),
            )
            saved += 1
        except Exception as e:
            logger.warning(f"report crawl {code}: {e}")
            continue
    return {
        "rows": saved,
        "message": f"range={start_date or '-'}~{end_date or '-'}, saved={saved}",
    }
