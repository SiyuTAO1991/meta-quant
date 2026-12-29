# -*- coding: utf-8 -*-
"""财务数据采集（AkShare）。

全市场：按报告期调用东财业绩快报/三大报表接口。
指定股票：沿用逐只财务指标接口，并限定到所选报告期。
"""
from __future__ import annotations

from typing import Callable

import akshare as ak
import pandas as pd
from loguru import logger

from app.config import get_settings
from app.database import execute_many, execute_query

INSERT_SQL = """
    INSERT INTO trade_stock_financial
    (stock_code, report_date, revenue, net_profit, eps, roe, roa,
     gross_margin, net_margin, debt_ratio, current_ratio,
     operating_cashflow, total_assets, total_equity, data_source)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON DUPLICATE KEY UPDATE
    revenue=COALESCE(VALUES(revenue), revenue),
    net_profit=COALESCE(VALUES(net_profit), net_profit),
    eps=COALESCE(VALUES(eps), eps),
    roe=COALESCE(VALUES(roe), roe),
    roa=COALESCE(VALUES(roa), roa),
    gross_margin=COALESCE(VALUES(gross_margin), gross_margin),
    net_margin=COALESCE(VALUES(net_margin), net_margin),
    debt_ratio=COALESCE(VALUES(debt_ratio), debt_ratio),
    current_ratio=COALESCE(VALUES(current_ratio), current_ratio),
    operating_cashflow=COALESCE(VALUES(operating_cashflow), operating_cashflow),
    total_assets=COALESCE(VALUES(total_assets), total_assets),
    total_equity=COALESCE(VALUES(total_equity), total_equity)
"""

REPORT_PERIODS = {
    "0331": "一季报",
    "0630": "半年报",
    "0930": "三季报",
    "1231": "年报",
}

ProgressCb = Callable[[str, int], None]


def _safe_float(val):
    if val is None:
        return None
    try:
        if str(val).strip() in ("", "--", "None", "nan", "NaN"):
            return None
        v = float(val)
        return v if v == v else None
    except (ValueError, TypeError):
        return None


def _to_symbol(ts_code: str) -> str:
    return ts_code.split(".")[0]


def _symbol_to_ts_code(symbol: str) -> str:
    code = str(symbol or "").strip().upper()
    if not code:
        return ""
    if "." in code:
        return code
    digits = "".join(ch for ch in code if ch.isdigit())
    if len(digits) != 6:
        return ""
    if digits.startswith(("4", "8")) or digits.startswith("92"):
        return f"{digits}.BJ"
    if digits.startswith(("5", "6", "9")):
        return f"{digits}.SH"
    return f"{digits}.SZ"


def normalize_report_period(value: str | None) -> str:
    """校验并返回报告期 YYYYMMDD（0331/0630/0930/1231）。"""
    raw = str(value or "").strip().replace("-", "").replace("/", "")
    if len(raw) != 8 or not raw.isdigit():
        raise ValueError("请选择报告期（年份 + 一季报/半年报/三季报/年报）")
    if raw[4:] not in REPORT_PERIODS:
        raise ValueError("财务数据仅支持按报告期采集：0331/0630/0930/1231")
    return raw


def _pick(row: pd.Series, *names):
    """按候选列名取值；优先精确匹配，避免误命中增长率等衍生字段。"""
    cols = [str(c) for c in row.index]

    def _ok(col: str, name: str) -> bool:
        if "增长率" in col or "比重" in col or "同比" in col or "环比" in col:
            return False
        return col == name or col.startswith(name)

    for name in names:
        if name in row.index:
            val = _safe_float(row[name])
            if val is not None:
                return val
    for name in names:
        for col in cols:
            if _ok(col, name):
                val = _safe_float(row[col])
                if val is not None:
                    return val
    return None


def _clamp_ratio(val):
    """适配表字段 DECIMAL(10,4)，避免极端比率写库失败。"""
    num = _safe_float(val)
    if num is None:
        return None
    limit = 999999.9999
    if num > limit:
        return limit
    if num < -limit:
        return -limit
    return num


def _ratio(numer, denom):
    if numer is None or denom in (None, 0):
        return None
    try:
        return _clamp_ratio(float(numer) / float(denom) * 100.0)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _crawl_one(stock_code: str, report_period: str) -> int:
    symbol = _to_symbol(stock_code)
    try:
        df = ak.stock_financial_analysis_indicator(symbol=symbol)
    except Exception as e:
        logger.warning(f"finance indicator {stock_code} failed: {e}")
        return 0
    if df is None or len(df) == 0:
        return 0

    date_col = "日期" if "日期" in df.columns else df.columns[0]
    df = df.copy()
    df["_report_date"] = pd.to_datetime(df[date_col], errors="coerce")
    df = df.dropna(subset=["_report_date"])
    target = pd.to_datetime(report_period, format="%Y%m%d", errors="coerce")
    if pd.isna(target):
        return 0
    df = df[df["_report_date"] == target]

    rows = []
    for _, row in df.iterrows():
        report_date = row["_report_date"].strftime("%Y-%m-%d")
        revenue = _pick(row, "营业总收入(元)", "营业收入(元)", "营业总收入", "营业收入")
        net_profit = _pick(
            row,
            "扣除非经常性损益后的净利润(元)",
            "净利润(元)",
            "净利润",
        )
        rows.append(
            (
                stock_code,
                report_date,
                revenue,
                net_profit,
                _clamp_ratio(_pick(row, "摊薄每股收益(元)", "加权每股收益(元)", "每股收益_调整后(元)", "摊薄每股收益", "每股收益")),
                _clamp_ratio(_pick(row, "净资产收益率(%)", "加权净资产收益率(%)", "净资产收益率", "加权净资产收益率")),
                _clamp_ratio(_pick(row, "总资产净利润率(%)", "总资产利润率(%)", "资产报酬率(%)", "总资产净利率")),
                _clamp_ratio(_pick(row, "销售毛利率(%)", "销售毛利率", "毛利率")),
                _clamp_ratio(_pick(row, "销售净利率(%)", "销售净利率", "净利率")) or _ratio(net_profit, revenue),
                _clamp_ratio(_pick(row, "资产负债率(%)", "资产负债率")),
                _clamp_ratio(_pick(row, "流动比率")),
                _pick(row, "每股经营性现金流(元)"),
                _pick(row, "总资产(元)", "总资产"),
                _pick(row, "股东权益合计(元)", "净资产(元)", "股东权益合计"),
                "akshare",
            )
        )
    if rows:
        execute_many(INSERT_SQL, rows)
    return len(rows)


def _fetch_market_table(name: str, fetcher, period: str) -> pd.DataFrame:
    try:
        df = fetcher(date=period)
    except Exception as e:
        logger.warning(f"financial market {name} {period} failed: {e}")
        return pd.DataFrame()
    if df is None or len(df) == 0:
        logger.warning(f"financial market {name} {period} empty")
        return pd.DataFrame()
    work = df.copy()
    if "股票代码" not in work.columns:
        logger.warning(f"financial market {name} missing 股票代码")
        return pd.DataFrame()
    work["_ts_code"] = work["股票代码"].map(_symbol_to_ts_code)
    work = work[work["_ts_code"] != ""]
    return work


def _merge_market_period(period: str, on_progress: ProgressCb | None = None) -> list[tuple]:
    steps = [
        ("业绩快报", lambda date: ak.stock_yjbb_em(date=date)),
        ("利润表", lambda date: ak.stock_lrb_em(date=date)),
        ("资产负债表", lambda date: ak.stock_zcfz_em(date=date)),
        ("现金流量表", lambda date: ak.stock_xjll_em(date=date)),
    ]
    merged: dict[str, dict] = {}
    for i, (name, fetcher) in enumerate(steps, 1):
        if on_progress:
            on_progress(f"period={period} fetching {name} ({i}/4)", 0)
        df = _fetch_market_table(name, fetcher, period)
        logger.info(f"financial market {name} {period}: rows={len(df)}")
        for _, row in df.iterrows():
            code = row["_ts_code"]
            item = merged.setdefault(code, {"stock_code": code})
            if name == "业绩快报":
                item["eps"] = _pick(row, "每股收益")
                item["revenue"] = _pick(row, "营业总收入-营业总收入", "营业总收入")
                item["net_profit"] = _pick(row, "净利润-净利润", "净利润")
                item["roe"] = _pick(row, "净资产收益率")
                item["gross_margin"] = _pick(row, "销售毛利率")
                item["ocf_ps"] = _pick(row, "每股经营现金流量")
            elif name == "利润表":
                item["net_profit"] = item.get("net_profit") or _pick(row, "净利润")
                item["revenue"] = item.get("revenue") or _pick(row, "营业总收入", "营业收入")
            elif name == "资产负债表":
                item["total_assets"] = _pick(row, "资产-总资产", "总资产")
                item["total_equity"] = _pick(row, "股东权益合计")
                item["debt_ratio"] = _pick(row, "资产负债率")
            elif name == "现金流量表":
                item["operating_cashflow"] = _pick(row, "经营性现金流-现金流量净额")

    report_date = f"{period[:4]}-{period[4:6]}-{period[6:8]}"
    rows: list[tuple] = []
    for item in merged.values():
        revenue = item.get("revenue")
        net_profit = item.get("net_profit")
        total_assets = item.get("total_assets")
        rows.append(
            (
                item["stock_code"],
                report_date,
                revenue,
                net_profit,
                _clamp_ratio(item.get("eps")),
                _clamp_ratio(item.get("roe")),
                _ratio(net_profit, total_assets),
                _clamp_ratio(item.get("gross_margin")),
                _ratio(net_profit, revenue),
                _clamp_ratio(item.get("debt_ratio")),
                None,
                item.get("operating_cashflow"),
                total_assets,
                item.get("total_equity"),
                "eastmoney",
            )
        )
    return rows


def run_financial_market_crawl(
    report_period: str,
    on_progress: ProgressCb | None = None,
) -> dict:
    period = normalize_report_period(report_period)
    if on_progress:
        on_progress(f"period={period} start market crawl", 0)
    rows = _merge_market_period(period, on_progress=on_progress)
    affected = execute_many(INSERT_SQL, rows) if rows else 0
    saved = len(rows)
    if on_progress:
        on_progress(
            f"period={period} saved stocks={saved} affected={affected}",
            saved,
        )
    return {
        "rows": saved,
        "message": (
            f"period={period}({REPORT_PERIODS.get(period[4:], period)}), "
            f"stocks={saved}, affected={affected}; mode=market_by_period"
        ),
        "failed": [],
        "skipped": 0,
    }


def run_financial_crawl(
    stock_codes: list[str] | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    *,
    market: bool = False,
    on_progress: ProgressCb | None = None,
) -> dict:
    period = normalize_report_period(start_date or end_date)
    if market or not stock_codes:
        return run_financial_market_crawl(period, on_progress=on_progress)

    settings = get_settings()
    codes = list(stock_codes or settings.default_stocks)
    total = 0
    failed = []
    for i, code in enumerate(codes, 1):
        try:
            total += _crawl_one(code, period)
        except Exception as e:
            logger.error(f"financial crawl {code}: {e}")
            failed.append(code)
        if on_progress and (i % 5 == 0 or i == len(codes)):
            on_progress(
                f"period={period} stocks={i}/{len(codes)} rows={total} failed={len(failed)}",
                total,
            )
    return {
        "rows": total,
        "message": (
            f"period={period}({REPORT_PERIODS.get(period[4:], period)}), "
            f"rows={total}, failed={len(failed)}; mode=by_stock"
        ),
        "failed": failed,
        "skipped": 0,
    }
