# -*- coding: utf-8 -*-
"""智能研报结构化上下文采集。"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from loguru import logger

from app.services import finance_service, news_service, report_service, stock_service
from app.services.rag_service import retrieve_context


def _safe_json(obj: Any, limit: int = 6000) -> str:
    try:
        text = json.dumps(obj, ensure_ascii=False, default=str)
    except Exception:
        text = str(obj)
    if len(text) > limit:
        return text[:limit] + "...(truncated)"
    return text


def gather_structured_context(stock_code: str, stock_name: str = "", years: int = 5) -> dict[str, Any]:
    """汇总财务、新闻、行情、一致预期，供五步法使用。"""
    code = (stock_code or "").strip().upper()
    name = (stock_name or "").strip()
    end_year = datetime.now().year
    start_year = end_year - max(1, years) + 1
    parts: list[str] = []
    used: list[str] = []

    # 财务
    try:
        fina = finance_service.query_finance_indicator(code, start_year, end_year)
        if fina:
            keys = (
                "stock_code",
                "report_date",
                "revenue",
                "net_profit",
                "eps",
                "roe",
                "roa",
                "gross_margin",
                "net_margin",
                "debt_ratio",
                "operating_cashflow",
                "total_assets",
                "total_equity",
            )
            slim = [{k: row.get(k) for k in keys if k in row} for row in fina[:12]]
            parts.append("【财务指标】\n" + _safe_json(slim, 4500))
            used.append("财务")
    except Exception as e:
        logger.warning(f"smart_report finance gather failed: {e}")
        parts.append(f"【财务指标】获取失败: {e}")

    # 新闻
    try:
        news = news_service.query_stock_news(code, page=1, size=8)
        items = news.get("items") or []
        if items:
            slim = [
                {
                    "title": it.get("title"),
                    "published_at": it.get("published_at"),
                    "news_type": it.get("news_type"),
                }
                for it in items
            ]
            parts.append("【近期新闻】\n" + _safe_json(slim, 2500))
            used.append("新闻")
    except Exception as e:
        logger.warning(f"smart_report news gather failed: {e}")

    # 行情（近 60 日）
    try:
        end = datetime.now().strftime("%Y%m%d")
        start = (datetime.now() - timedelta(days=120)).strftime("%Y%m%d")
        bars = stock_service.query_stock_daily(code, start, end)
        if bars:
            recent = bars[-20:]
            slim = [
                {
                    "trade_date": b.get("trade_date"),
                    "close": b.get("close_price"),
                    "open": b.get("open_price"),
                    "high": b.get("high_price"),
                    "low": b.get("low_price"),
                    "volume": b.get("volume"),
                    "turnover_rate": b.get("turnover_rate"),
                }
                for b in recent
            ]
            parts.append("【近20个交易日行情】\n" + _safe_json(slim, 2000))
            used.append("行情")
    except Exception as e:
        logger.warning(f"smart_report price gather failed: {e}")

    # 一致预期
    try:
        consensus = report_service.query_report_list(code, page=1, size=8)
        items = consensus.get("items") or []
        if items:
            slim = [
                {
                    "broker": it.get("broker"),
                    "report_date": it.get("report_date"),
                    "rating": it.get("rating"),
                    "target_price": it.get("target_price"),
                    "eps_forecast_current": it.get("eps_forecast_current"),
                    "eps_forecast_next": it.get("eps_forecast_next"),
                }
                for it in items
            ]
            parts.append("【券商一致预期】\n" + _safe_json(slim, 2500))
            used.append("一致预期")
    except Exception as e:
        logger.warning(f"smart_report consensus gather failed: {e}")

    display_name = name or code
    header = f"标的: {display_name} ({code})"
    return {
        "extra_context": header + "\n\n" + ("\n\n".join(parts) if parts else "（暂无结构化数据）"),
        "data_sources": " + ".join(used) if used else "无结构化数据",
        "used": used,
    }


def gather_rag_for_step(
    stock_code: str,
    stock_name: str,
    rag_query: str,
    *,
    doc_id: int | None = None,
    top_k: int = 6,
) -> dict[str, Any]:
    query = f"{stock_name or stock_code} {rag_query}".strip()
    return retrieve_context(
        query,
        stock_code=stock_code,
        doc_id=doc_id,
        top_k=top_k,
    )
