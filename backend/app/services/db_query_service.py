# -*- coding: utf-8 -*-
"""只读 SQL 查询：给量化助手 / 前端 text-to-sql 使用。"""
from __future__ import annotations

import re
from typing import Any

from app.database import execute_query
from app.schemas.common import serialize_row

ALLOWED_TABLES = {
    "trade_stock_daily",
    "trade_stock_financial",
    "trade_stock_news",
    "trade_macro_indicator",
    "trade_rate_daily",
    "trade_report_consensus",
    "trade_calendar_event",
    "trade_backtest_task",
    "trade_backtest_result",
    "trade_backtest_trade",
    "trade_rag_document",
    "trade_smart_report",
    "trade_crawl_task_log",
    "trade_strategy_info",
}

_COMMENT_RE = re.compile(r"/\*.*?\*/|--[^\n]*", re.S)
_FORBIDDEN_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|REPLACE|GRANT|REVOKE|"
    r"LOAD|OUTFILE|DUMPFILE|LOCK|UNLOCK|CALL|EXEC|EXECUTE|SET|USE|SHOW|"
    r"DESCRIBE|EXPLAIN|HANDLER|DO|SLEEP|BENCHMARK|INTO)\b",
    re.I,
)
_TABLE_RE = re.compile(r"\b(?:FROM|JOIN)\s+`?([A-Za-z0-9_]+)`?", re.I)
_LIMIT_RE = re.compile(r"\bLIMIT\s+\d+", re.I)


def describe_schema() -> dict[str, Any]:
    rows = execute_query(
        """
        SELECT TABLE_NAME, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_KEY, COLUMN_COMMENT
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
        ORDER BY TABLE_NAME, ORDINAL_POSITION
        """
    )
    tables: dict[str, dict[str, Any]] = {}
    for row in rows:
        name = str(row.get("TABLE_NAME") or "")
        if name not in ALLOWED_TABLES:
            continue
        item = tables.setdefault(name, {"table": name, "columns": []})
        item["columns"].append(
            {
                "name": row.get("COLUMN_NAME"),
                "type": row.get("COLUMN_TYPE"),
                "nullable": row.get("IS_NULLABLE"),
                "key": row.get("COLUMN_KEY"),
                "comment": row.get("COLUMN_COMMENT") or "",
            }
        )
    return {"tables": list(tables.values()), "allowed": sorted(ALLOWED_TABLES)}


def _normalize_sql(sql: str) -> str:
    text = _COMMENT_RE.sub(" ", sql or "")
    text = " ".join(text.split())
    return text.strip().rstrip(";")


def run_select(sql: str, limit: int = 50) -> dict[str, Any]:
    cleaned = _normalize_sql(sql)
    if not cleaned:
        raise ValueError("SQL 不能为空")
    if ";" in cleaned:
        raise ValueError("只允许单条 SELECT 语句")
    if not re.match(r"^SELECT\b", cleaned, re.I):
        raise ValueError("只允许 SELECT 查询")
    if _FORBIDDEN_RE.search(cleaned):
        raise ValueError("查询包含不允许的关键字")
    tables = {m.group(1) for m in _TABLE_RE.finditer(cleaned)}
    if not tables:
        raise ValueError("查询必须包含 FROM 子句中的业务表")
    unknown = sorted(t for t in tables if t not in ALLOWED_TABLES)
    if unknown:
        raise ValueError(f"不允许查询表: {', '.join(unknown)}")

    cap = max(1, min(int(limit or 50), 200))
    if not _LIMIT_RE.search(cleaned):
        cleaned = f"{cleaned} LIMIT {cap}"
    else:
        # 仍强制上限：外层再包一层
        cleaned = f"SELECT * FROM ({cleaned}) AS _agent_q LIMIT {cap}"

    rows = execute_query(cleaned)
    items = [serialize_row(r) for r in rows]
    columns = list(items[0].keys()) if items else []
    return {
        "sql": cleaned,
        "columns": columns,
        "row_count": len(items),
        "limit": cap,
        "items": items,
    }
