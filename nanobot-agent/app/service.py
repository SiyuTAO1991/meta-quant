# -*- coding: utf-8 -*-
"""会话、流式对话、确认写操作。"""
from __future__ import annotations

import json
import uuid
from typing import Any, AsyncIterator

from nanobot import (
    STREAM_EVENT_RUN_COMPLETED,
    STREAM_EVENT_RUN_FAILED,
    STREAM_EVENT_TEXT_DELTA,
    STREAM_EVENT_TOOL_COMPLETED,
    STREAM_EVENT_TOOL_FAILED,
    STREAM_EVENT_TOOL_STARTED,
)

from app.client import QuantApiError, client
from app.pending import list_pending, pop_pending
from app.runtime import bot_meta, get_bot
from app.tools import set_tool_session

_RUNS: dict[str, Any] = {}


def _session_key(raw: str | None) -> str:
    key = (raw or "").strip()
    if key:
        return key if key.startswith("agent:") else f"agent:{key}"
    return f"agent:{uuid.uuid4().hex[:12]}"


def _event_payload(event: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"type": event.type}
    if event.delta:
        payload["delta"] = event.delta
    if event.content:
        payload["content"] = event.content
    if event.name:
        payload["name"] = event.name
    if event.arguments:
        payload["arguments"] = event.arguments
    if event.error:
        payload["error"] = event.error
    if event.result is not None:
        payload["result"] = {
            "content": event.result.content,
            "tools_used": event.result.tools_used,
            "stop_reason": event.result.stop_reason,
            "error": event.result.error,
        }
    if event.metadata:
        payload["metadata"] = event.metadata
    return payload


async def get_meta() -> dict[str, Any]:
    backend_ok = False
    backend = {}
    try:
        backend = await client.health()
        backend_ok = backend.get("status") == "up"
    except Exception as exc:
        backend = {"error": str(exc)}
    await get_bot()
    meta = bot_meta()
    meta["backend_ok"] = backend_ok
    meta["backend"] = backend
    return meta


async def list_sessions() -> list[dict[str, Any]]:
    bot = await get_bot()
    rows = await bot.sessions.list()
    out = []
    for row in rows:
        item = row.to_dict() if hasattr(row, "to_dict") else dict(row)
        if str(item.get("key") or "").startswith("agent:"):
            out.append(item)
    return out


async def create_session() -> dict[str, Any]:
    bot = await get_bot()
    key = _session_key(None)
    await bot.sessions.ingest(
        key,
        [],
        metadata={"title": "新会话"},
        source="meta-quant",
    )
    return {"session_key": key, "title": "新会话"}


async def session_history(session_key: str) -> dict[str, Any]:
    bot = await get_bot()
    snap = await bot.sessions.get(_session_key(session_key))
    if snap is None:
        return {"key": _session_key(session_key), "messages": []}
    return snap.to_dict() if hasattr(snap, "to_dict") else {"key": session_key, "messages": []}


async def delete_session(session_key: str) -> dict[str, Any]:
    bot = await get_bot()
    key = _session_key(session_key)
    deleted = await bot.sessions.delete(key)
    return {"deleted": bool(deleted), "session_key": key}


async def stop_chat(session_key: str) -> dict[str, Any]:
    run = _RUNS.get(session_key)
    if run is None:
        return {"stopped": False, "message": "当前没有进行中的生成"}
    await run.cancel()
    _RUNS.pop(session_key, None)
    return {"stopped": True, "session_key": session_key}


async def stream_chat(message: str, session_key: str | None) -> AsyncIterator[str]:
    bot = await get_bot()
    key = _session_key(session_key)
    set_tool_session(key)
    run = await bot.run_streamed(message, session_key=key, channel="web", chat_id=key)
    _RUNS[key] = run
    yield _sse({"type": "session", "session_key": key})
    try:
        async for event in run.stream_events():
            yield _sse(_event_payload(event))
            if event.type in {STREAM_EVENT_RUN_COMPLETED, STREAM_EVENT_RUN_FAILED}:
                break
        await run.wait()
    except Exception as exc:
        yield _sse({"type": STREAM_EVENT_RUN_FAILED, "error": str(exc)})
    finally:
        _RUNS.pop(key, None)
        pending = list_pending(key)
        if pending:
            yield _sse({"type": "pending", "items": pending})
        yield _sse({"type": "done", "session_key": key})


def _sse(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"


async def confirm_action(action_id: str, approved: bool = True) -> dict[str, Any]:
    item = pop_pending(action_id)
    if not item:
        raise ValueError("确认任务不存在或已处理")
    if not approved:
        return {"approved": False, "action": item["action"], "message": "用户已取消"}
    action = item["action"]
    params = item.get("params") or {}
    if action == "trigger_crawl":
        data = await client.post("/quant/crawl/task/trigger", params, timeout=30.0)
    elif action == "generate_smart_report":
        data = await client.post("/quant/smart-report/generate", params, timeout=60.0)
    else:
        raise ValueError(f"不支持的确认动作: {action}")
    return {"approved": True, "action": action, "result": data}


async def list_reports() -> dict[str, Any]:
    from app.config import get_settings

    reports = get_settings().workspace_path / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    items = []
    for path in sorted(reports.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True):
        items.append({"name": path.name, "size": path.stat().st_size})
    return {"items": items}


# silence unused imports used as documentation of event types
_ = (
    STREAM_EVENT_TEXT_DELTA,
    STREAM_EVENT_TOOL_STARTED,
    STREAM_EVENT_TOOL_COMPLETED,
    STREAM_EVENT_TOOL_FAILED,
    QuantApiError,
)
