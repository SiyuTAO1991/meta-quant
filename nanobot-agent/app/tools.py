# -*- coding: utf-8 -*-
"""量化助手自定义工具：全部通过 HTTP 调用 backend。"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Awaitable, Callable

from nanobot.agent.tools.base import Tool, ToolResult

from app.client import QuantApiError, client
from app.config import get_settings
from app.pending import add_pending

Handler = Callable[..., Awaitable[Any]]

_SESSION_KEY = {"value": "agent:default"}


def set_tool_session(session_key: str) -> None:
    _SESSION_KEY["value"] = session_key or "agent:default"


def current_session() -> str:
    return _SESSION_KEY["value"]


def _dump(data: Any, limit: int = 12000) -> str:
    text = json.dumps(data, ensure_ascii=False, default=str)
    if len(text) > limit:
        return text[:limit] + "\n...[truncated]"
    return text


def _today() -> str:
    return date.today().strftime("%Y%m%d")


def _days_ago(n: int) -> str:
    return (date.today() - timedelta(days=n)).strftime("%Y%m%d")


class QuantTool(Tool):
    def __init__(
        self,
        name: str,
        description: str,
        parameters: dict[str, Any],
        handler: Handler,
        *,
        read_only: bool = True,
    ) -> None:
        self._name = name
        self._description = description
        self._parameters = parameters
        self._handler = handler
        self._read_only = read_only

    @property
    def name(self) -> str:
        return self._name

    @property
    def description(self) -> str:
        return self._description

    @property
    def parameters(self) -> dict[str, Any]:
        return self._parameters

    @property
    def read_only(self) -> bool:
        return self._read_only

    async def execute(self, **kwargs: Any) -> Any:
        try:
            result = await self._handler(**kwargs)
            if isinstance(result, ToolResult):
                return result
            if isinstance(result, str):
                return result
            return _dump(result)
        except QuantApiError as exc:
            return ToolResult.error(str(exc))
        except Exception as exc:
            return ToolResult.error(f"{self._name} 执行失败: {exc}")


def _obj(properties: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "object", "properties": properties}
    if required:
        schema["required"] = required
    return schema


async def _list_stocks(**_: Any) -> Any:
    return await client.get("/quant/stock/list")


async def _query_kline(ts_code: str, start_date: str = "", end_date: str = "", days: int = 20) -> Any:
    end = end_date or _today()
    start = start_date or _days_ago(max(int(days or 20) * 2, 30))
    rows = await client.post(
        "/quant/stock/daily",
        {"ts_code": ts_code, "start_date": start, "end_date": end},
    )
    if isinstance(rows, list) and days:
        rows = rows[-int(days) :]
    return {"ts_code": ts_code, "bars": rows}


async def _query_index(index_code: str = "000001.SH", start_date: str = "", end_date: str = "", days: int = 20) -> Any:
    end = end_date or _today()
    start = start_date or _days_ago(max(int(days or 20) * 2, 30))
    rows = await client.post(
        "/quant/stock/index/daily",
        {"index_code": index_code, "start_date": start, "end_date": end},
    )
    if isinstance(rows, list) and days:
        rows = rows[-int(days) :]
    return {"index_code": index_code, "bars": rows}


async def _query_finance(ts_code: str, start_year: int = 2020, end_year: int = 2026, period: str = "") -> Any:
    if period:
        return await client.post("/quant/finance/income", {"ts_code": ts_code, "period": period})
    return await client.post(
        "/quant/finance/indicator",
        {"ts_code": ts_code, "start_year": start_year, "end_year": end_year},
    )


async def _compare_finance(ts_codes: list[str] | str, year: int = 2025) -> Any:
    if isinstance(ts_codes, str):
        codes = [c.strip() for c in ts_codes.replace("，", ",").split(",") if c.strip()]
    else:
        codes = list(ts_codes or [])
    return await client.post("/quant/finance/compare", {"ts_codes": codes, "year": year})


async def _query_news(ts_code: str = "", keyword: str = "", start_date: str = "", page: int = 1, size: int = 10) -> Any:
    if ts_code:
        return await client.post(
            "/quant/news/stock",
            {"ts_code": ts_code, "keyword": keyword, "start_date": start_date, "page": page, "size": size},
        )
    return await client.post("/quant/news/hot", {"page": page, "size": size})


async def _query_news_detail(news_id: int) -> Any:
    return await client.post("/quant/news/detail", {"news_id": news_id})


async def _query_report(ts_code: str, org: str = "", rating: str = "", page: int = 1, size: int = 10) -> Any:
    return await client.post(
        "/quant/report/list",
        {"ts_code": ts_code, "org": org, "rating": rating, "page": page, "size": size},
    )


async def _query_macro(indicator_code: str = "CPI", start_date: str = "20240101", end_date: str = "") -> Any:
    return await client.post(
        "/quant/macro/trend",
        {"indicator_code": indicator_code, "start_date": start_date, "end_date": end_date or _today()},
    )


async def _query_calendar(start_date: str = "", end_date: str = "", today_only: bool = False, level: str = "") -> Any:
    if today_only or (not start_date and not end_date):
        return await client.post("/quant/calendar/today", {"level": level, "page": 1, "size": 20})
    return await client.post(
        "/quant/calendar/list",
        {
            "start_date": start_date or _days_ago(7),
            "end_date": end_date or _today(),
            "level": level,
            "page": 1,
            "size": 20,
        },
    )


async def _query_catalyst(ts_code: str = "", event_type: str = "", start_date: str = "", end_date: str = "", today_only: bool = False) -> Any:
    if today_only:
        return await client.post("/quant/catalyst/event_today", {"level": "high"})
    return await client.post(
        "/quant/catalyst/event",
        {
            "ts_code": ts_code,
            "event_type": event_type,
            "start_date": start_date,
            "end_date": end_date,
            "level": "high",
        },
    )


async def _list_rag_docs(stock_code: str = "", page: int = 1, size: int = 20) -> Any:
    return await client.post("/quant/rag/docs/list", {"stock_code": stock_code, "page": page, "size": size})


async def _rag_search(question: str, stock_code: str = "", doc_id: int | None = None, top_k: int = 6) -> Any:
    body: dict[str, Any] = {"question": question, "stock_code": stock_code, "top_k": top_k}
    if doc_id:
        body["doc_id"] = doc_id
    return await client.post("/quant/rag/search", body, timeout=60.0)


async def _list_strategies() -> Any:
    return await client.post("/quant/strategy/list", {"page": 1, "page_size": 50})


async def _run_backtest(
    stock_list: list[str] | str,
    strategy_key: str = "macd",
    start_date: str = "",
    end_date: str = "",
    strategy_params: dict[str, Any] | None = None,
    cash: float = 100000,
) -> Any:
    if isinstance(stock_list, str):
        codes = [c.strip() for c in stock_list.replace("，", ",").split(",") if c.strip()]
    else:
        codes = list(stock_list or [])
    return await client.post(
        "/quant/backtest/run",
        {
            "stock_list": codes,
            "start_date": start_date or _days_ago(365),
            "end_date": end_date or _today(),
            "strategy_key": strategy_key or "macd",
            "strategy_params": strategy_params or {},
            "cash": cash,
            "commission": 0.0003,
            "enable_stamp_tax": True,
            "plot_curve": False,
        },
        timeout=180.0,
    )


async def _get_backtest(backtest_id: int) -> Any:
    return await client.post("/quant/backtest/report", {"backtest_id": backtest_id}, timeout=60.0)


async def _analyze_chan(ts_code: str, start_date: str = "", end_date: str = "") -> Any:
    return await client.post(
        "/quant/chan/analyze",
        {
            "ts_code": ts_code,
            "start_date": start_date or _days_ago(180),
            "end_date": end_date or _today(),
        },
        timeout=180.0,
    )


async def _describe_schema() -> Any:
    return await client.post("/quant/db/schema", {})


async def _query_db(sql: str, limit: int = 50) -> Any:
    return await client.post("/quant/db/query", {"sql": sql, "limit": limit})


async def _list_crawl(task_id: str = "", page: int = 1, size: int = 10) -> Any:
    return await client.post("/quant/crawl/task/log", {"task_id": task_id, "page": page, "size": size})


async def _trigger_crawl(task_id: str, ts_codes: str = "", start_date: str = "", end_date: str = "") -> Any:
    item = add_pending(
        current_session(),
        "trigger_crawl",
        {"task_id": task_id, "ts_codes": ts_codes, "start_date": start_date, "end_date": end_date},
        f"触发采集任务 {task_id}",
    )
    return {
        "status": "pending_confirm",
        "action_id": item["action_id"],
        "message": "采集属于写操作，请等待用户在量化助手页面确认后再执行。",
        "params": item["params"],
    }


async def _generate_smart_report(stock_code: str, stock_name: str = "", scene: str = "stock_deep", doc_id: int | None = None) -> Any:
    params: dict[str, Any] = {"stock_code": stock_code, "stock_name": stock_name, "scene": scene}
    if doc_id:
        params["doc_id"] = doc_id
    item = add_pending(
        current_session(),
        "generate_smart_report",
        params,
        f"生成 {stock_code} 智能研报",
    )
    return {
        "status": "pending_confirm",
        "action_id": item["action_id"],
        "message": "生成智能研报需要用户确认。也可直接在对话中按五步法撰写。",
        "params": params,
    }


async def _poll_smart_report(task_id: int) -> Any:
    return await client.post("/quant/smart-report/task", {"task_id": task_id})


async def _list_smart_report(stock_code: str = "", page: int = 1, size: int = 10) -> Any:
    return await client.post("/quant/smart-report/list", {"stock_code": stock_code, "page": page, "size": size})


async def _think_tool(reflection: str, next_steps: str = "") -> Any:
    return {
        "ok": True,
        "reflection": reflection,
        "next_steps": next_steps,
        "hint": "根据反思决定是否继续搜索、查库或开始写报告。",
    }


async def _save_report(title: str, content: str, filename: str = "") -> Any:
    workspace = get_settings().workspace_path
    reports = workspace / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in (filename or title or "report"))
    if not safe.endswith(".md"):
        safe += ".md"
    path = reports / safe
    path.write_text(content or "", encoding="utf-8")
    return {"saved": True, "path": f"reports/{safe}", "title": title}


async def _list_reports() -> Any:
    reports = get_settings().workspace_path / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    items = []
    for path in sorted(reports.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True):
        items.append({"name": path.name, "size": path.stat().st_size})
    return {"items": items}


async def _read_report(filename: str) -> Any:
    reports = get_settings().workspace_path / "reports"
    path = (reports / Path(filename).name).resolve()
    if reports.resolve() not in path.parents and path != reports.resolve():
        raise ValueError("只能读取 reports 目录内的文件")
    if not path.exists():
        raise ValueError("研报文件不存在")
    return {"filename": path.name, "content": path.read_text(encoding="utf-8")[:20000]}


def build_tools() -> list[Tool]:
    return [
        QuantTool("list_stocks", "列出库内已有日线的股票代码。", _obj({}), _list_stocks),
        QuantTool(
            "query_kline",
            "查询个股日K线。默认返回最近若干根K线，用于行情、走势、最新收盘价。",
            _obj(
                {
                    "ts_code": {"type": "string", "description": "如 600519.SH"},
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                    "days": {"type": "integer", "description": "返回最近N根，默认20"},
                },
                ["ts_code"],
            ),
            _query_kline,
        ),
        QuantTool(
            "query_index",
            "查询指数日线，默认上证指数。",
            _obj(
                {
                    "index_code": {"type": "string"},
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                    "days": {"type": "integer"},
                }
            ),
            _query_index,
        ),
        QuantTool(
            "query_finance",
            "查询财务指标趋势；若给 period=YYYYMMDD 则查单期。",
            _obj(
                {
                    "ts_code": {"type": "string"},
                    "start_year": {"type": "integer"},
                    "end_year": {"type": "integer"},
                    "period": {"type": "string"},
                },
                ["ts_code"],
            ),
            _query_finance,
        ),
        QuantTool(
            "compare_finance",
            "多家公司同一年财务对比。ts_codes 可为数组或逗号分隔字符串。",
            _obj(
                {
                    "ts_codes": {"description": "股票代码列表或逗号分隔字符串"},
                    "year": {"type": "integer"},
                },
                ["ts_codes"],
            ),
            _compare_finance,
        ),
        QuantTool(
            "query_news",
            "查询个股新闻；不传 ts_code 则查热点新闻。",
            _obj(
                {
                    "ts_code": {"type": "string"},
                    "keyword": {"type": "string"},
                    "start_date": {"type": "string"},
                    "page": {"type": "integer"},
                    "size": {"type": "integer"},
                }
            ),
            _query_news,
        ),
        QuantTool(
            "query_news_detail",
            "按新闻ID读取详情。",
            _obj({"news_id": {"type": "integer"}}, ["news_id"]),
            _query_news_detail,
        ),
        QuantTool(
            "query_report",
            "查询券商一致预期/研报列表。",
            _obj(
                {
                    "ts_code": {"type": "string"},
                    "org": {"type": "string"},
                    "rating": {"type": "string"},
                    "page": {"type": "integer"},
                    "size": {"type": "integer"},
                },
                ["ts_code"],
            ),
            _query_report,
        ),
        QuantTool(
            "query_macro",
            "查询宏观指标走势。indicator_code 如 CPI/PPI/PMI/M2/LPR_1Y/CN_BOND_10Y/US_BOND_10Y。",
            _obj(
                {
                    "indicator_code": {"type": "string"},
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                }
            ),
            _query_macro,
        ),
        QuantTool(
            "query_calendar",
            "查询财经日历。today_only=true 时查当日事件。",
            _obj(
                {
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                    "today_only": {"type": "boolean"},
                    "level": {"type": "string"},
                }
            ),
            _query_calendar,
        ),
        QuantTool(
            "query_catalyst",
            "查询事件催化剂。today_only=true 时查当日高影响事件。",
            _obj(
                {
                    "ts_code": {"type": "string"},
                    "event_type": {"type": "string"},
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                    "today_only": {"type": "boolean"},
                }
            ),
            _query_catalyst,
        ),
        QuantTool(
            "list_rag_docs",
            "列出已上传财报文档及状态。",
            _obj({"stock_code": {"type": "string"}, "page": {"type": "integer"}, "size": {"type": "integer"}}),
            _list_rag_docs,
        ),
        QuantTool(
            "rag_search",
            "检索财报片段并返回页码来源，不二次调用问答模型。",
            _obj(
                {
                    "question": {"type": "string"},
                    "stock_code": {"type": "string"},
                    "doc_id": {"type": "integer"},
                    "top_k": {"type": "integer"},
                },
                ["question"],
            ),
            _rag_search,
        ),
        QuantTool("list_strategies", "列出可用回测策略。", _obj({}), _list_strategies),
        QuantTool(
            "run_backtest",
            "运行策略回测。strategy_key 默认 macd，也可用 double_ma 等。",
            _obj(
                {
                    "stock_list": {"description": "股票代码数组或逗号分隔"},
                    "strategy_key": {"type": "string"},
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                    "strategy_params": {"type": "object"},
                    "cash": {"type": "number"},
                },
                ["stock_list"],
            ),
            _run_backtest,
        ),
        QuantTool(
            "get_backtest",
            "按 backtest_id 读取回测报告。",
            _obj({"backtest_id": {"type": "integer"}}, ["backtest_id"]),
            _get_backtest,
        ),
        QuantTool(
            "analyze_chan",
            "缠论结构分析：笔、中枢、买卖点。",
            _obj(
                {"ts_code": {"type": "string"}, "start_date": {"type": "string"}, "end_date": {"type": "string"}},
                ["ts_code"],
            ),
            _analyze_chan,
        ),
        QuantTool("describe_schema", "查看可查询业务表结构。写 SQL 前先调用。", _obj({}), _describe_schema),
        QuantTool(
            "query_db",
            "执行只读 SELECT。必须先 describe_schema。禁止写操作。",
            _obj({"sql": {"type": "string"}, "limit": {"type": "integer"}}, ["sql"]),
            _query_db,
        ),
        QuantTool(
            "list_crawl",
            "查看采集任务日志。",
            _obj({"task_id": {"type": "string"}, "page": {"type": "integer"}, "size": {"type": "integer"}}),
            _list_crawl,
        ),
        QuantTool(
            "trigger_crawl",
            "申请触发采集任务。不会立即执行，需用户在页面确认。财务采集日期必须是报告期 YYYYMMDD。",
            _obj(
                {
                    "task_id": {"type": "string", "description": "daily_bar/financial/macro/news/report/calendar"},
                    "ts_codes": {"type": "string"},
                    "start_date": {"type": "string"},
                    "end_date": {"type": "string"},
                },
                ["task_id"],
            ),
            _trigger_crawl,
            read_only=False,
        ),
        QuantTool(
            "generate_smart_report",
            "申请走现有智能研报流水线。需用户确认。对话内五步法写作不必调用本工具。",
            _obj(
                {
                    "stock_code": {"type": "string"},
                    "stock_name": {"type": "string"},
                    "scene": {"type": "string"},
                    "doc_id": {"type": "integer"},
                },
                ["stock_code"],
            ),
            _generate_smart_report,
            read_only=False,
        ),
        QuantTool(
            "poll_smart_report",
            "查询智能研报任务进度与结果。",
            _obj({"task_id": {"type": "integer"}}, ["task_id"]),
            _poll_smart_report,
        ),
        QuantTool(
            "list_smart_report",
            "列出已生成的智能研报任务。",
            _obj({"stock_code": {"type": "string"}, "page": {"type": "integer"}, "size": {"type": "integer"}}),
            _list_smart_report,
        ),
        QuantTool(
            "think_tool",
            "深度研究反思：记录已掌握信息、缺口和下一步。每轮搜索后应调用。",
            _obj({"reflection": {"type": "string"}, "next_steps": {"type": "string"}}, ["reflection"]),
            _think_tool,
        ),
        QuantTool(
            "save_report",
            "将 Markdown 研报保存到工作区 reports 目录。",
            _obj(
                {"title": {"type": "string"}, "content": {"type": "string"}, "filename": {"type": "string"}},
                ["title", "content"],
            ),
            _save_report,
            read_only=False,
        ),
        QuantTool("list_reports", "列出已保存的研报文件。", _obj({}), _list_reports),
        QuantTool(
            "read_report",
            "读取已保存研报内容。",
            _obj({"filename": {"type": "string"}}, ["filename"]),
            _read_report,
        ),
    ]
