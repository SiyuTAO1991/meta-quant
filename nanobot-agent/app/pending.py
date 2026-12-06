# -*- coding: utf-8 -*-
"""写操作待确认队列。"""
from __future__ import annotations

import threading
import uuid
from datetime import datetime
from typing import Any

_LOCK = threading.Lock()
_PENDING: dict[str, dict[str, Any]] = {}


def add_pending(session_key: str, action: str, params: dict[str, Any], summary: str) -> dict[str, Any]:
    action_id = uuid.uuid4().hex[:12]
    item = {
        "action_id": action_id,
        "session_key": session_key,
        "action": action,
        "params": params,
        "summary": summary,
        "status": "pending",
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    with _LOCK:
        _PENDING[action_id] = item
    return item


def list_pending(session_key: str = "") -> list[dict[str, Any]]:
    with _LOCK:
        items = list(_PENDING.values())
    if session_key:
        items = [i for i in items if i.get("session_key") == session_key and i.get("status") == "pending"]
    else:
        items = [i for i in items if i.get("status") == "pending"]
    return items


def pop_pending(action_id: str) -> dict[str, Any] | None:
    with _LOCK:
        item = _PENDING.get(action_id)
        if not item or item.get("status") != "pending":
            return None
        item["status"] = "confirmed"
        return dict(item)
