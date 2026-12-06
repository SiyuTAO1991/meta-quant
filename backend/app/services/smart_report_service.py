# -*- coding: utf-8 -*-
"""智能研报任务服务。"""
from __future__ import annotations

import json
import threading
from datetime import datetime
from typing import Any

from loguru import logger

from app.config import get_settings
from app.database import execute_insert, execute_query, execute_update
from app.schemas.common import serialize_row
from app.services import rag_service
from app.smart_report.pipeline import run_five_step_pipeline
from app.smart_report.prompts import SCENE_OPTIONS


def _ensure_table() -> None:
    execute_update(
        """
        CREATE TABLE IF NOT EXISTS trade_smart_report (
            id BIGINT AUTO_INCREMENT PRIMARY KEY,
            stock_code VARCHAR(20) NOT NULL,
            stock_name VARCHAR(100) DEFAULT '',
            scene VARCHAR(32) NOT NULL DEFAULT 'stock_deep',
            status VARCHAR(20) NOT NULL DEFAULT 'pending'
                COMMENT 'pending/running/success/failed',
            progress_json JSON NULL,
            steps_json JSON NULL,
            report_md LONGTEXT NULL,
            model VARCHAR(64) DEFAULT '',
            data_sources VARCHAR(255) DEFAULT '',
            doc_ids VARCHAR(255) DEFAULT '',
            error_msg VARCHAR(1000) DEFAULT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            KEY idx_smart_report_code (stock_code),
            KEY idx_smart_report_status (status),
            KEY idx_smart_report_created (created_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='智能研报任务'
        """
    )


def get_meta() -> dict[str, Any]:
    s = get_settings()
    rag_meta = rag_service.get_rag_meta()
    return {
        "llm_model": s.deepseek_model,
        "embed_model": rag_meta.get("embed_model"),
        "scenes": SCENE_OPTIONS,
        "report_types": rag_meta.get("report_types") or [],
        "framework": "国泰君安五步法（信息差→逻辑差→预期差→催化剂→结论+风险闭环）",
    }


def get_task(task_id: int) -> dict[str, Any]:
    _ensure_table()
    rows = execute_query(
        """
        SELECT id, stock_code, stock_name, scene, status, progress_json, steps_json,
               report_md, model, data_sources, doc_ids, error_msg, created_at, updated_at
        FROM trade_smart_report WHERE id=%s LIMIT 1
        """,
        (task_id,),
    )
    if not rows:
        raise ValueError(f"任务不存在: {task_id}")
    row = serialize_row(rows[0])
    for key in ("progress_json", "steps_json"):
        val = row.get(key)
        if isinstance(val, str) and val:
            try:
                row[key] = json.loads(val)
            except json.JSONDecodeError:
                pass
    return row


def list_tasks(stock_code: str = "", page: int = 1, size: int = 20) -> dict[str, Any]:
    _ensure_table()
    where = "1=1"
    params: list[Any] = []
    code = (stock_code or "").strip().upper()
    if code:
        where += " AND stock_code=%s"
        params.append(code)
    total_rows = execute_query(
        f"SELECT COUNT(*) AS cnt FROM trade_smart_report WHERE {where}",
        tuple(params),
    )
    total = int(total_rows[0]["cnt"]) if total_rows else 0
    page = max(1, page)
    size = max(1, min(size, 100))
    offset = (page - 1) * size
    rows = execute_query(
        f"""
        SELECT id, stock_code, stock_name, scene, status, model, data_sources,
               error_msg, created_at, updated_at,
               CASE WHEN report_md IS NULL OR report_md='' THEN 0 ELSE CHAR_LENGTH(report_md) END AS report_len
        FROM trade_smart_report
        WHERE {where}
        ORDER BY id DESC
        LIMIT %s OFFSET %s
        """,
        tuple(params + [size, offset]),
    )
    return {
        "total": total,
        "page": page,
        "size": size,
        "items": [serialize_row(r) for r in rows],
    }


def _set_task(task_id: int, **fields: Any) -> None:
    cols = []
    params: list[Any] = []
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for k, v in fields.items():
        cols.append(f"{k}=%s")
        if k in ("progress_json", "steps_json") and not isinstance(v, str):
            params.append(json.dumps(v, ensure_ascii=False, default=str))
        else:
            params.append(v)
    cols.append("updated_at=%s")
    params.append(now)
    params.append(task_id)
    execute_update(
        f"UPDATE trade_smart_report SET {', '.join(cols)} WHERE id=%s",
        tuple(params),
    )


def _run_task(task_id: int) -> None:
    try:
        task = get_task(task_id)
        _set_task(task_id, status="running", error_msg=None)

        def on_progress(p: dict[str, Any]) -> None:
            _set_task(task_id, status="running", progress_json=p)

        doc_id = None
        raw_docs = (task.get("doc_ids") or "").strip()
        if raw_docs:
            try:
                doc_id = int(raw_docs.split(",")[0])
            except ValueError:
                doc_id = None

        result = run_five_step_pipeline(
            stock_code=task["stock_code"],
            stock_name=task.get("stock_name") or "",
            scene=task.get("scene") or "stock_deep",
            doc_id=doc_id,
            on_progress=on_progress,
        )
        doc_ids = result.get("doc_ids") or ([] if doc_id is None else [doc_id])
        _set_task(
            task_id,
            status="success",
            progress_json={"step": 5, "total": 5, "name": "完成", "message": "研报生成完成"},
            steps_json=result.get("steps") or [],
            report_md=result.get("report_md") or "",
            model=result.get("model") or "",
            data_sources=result.get("data_sources") or "",
            doc_ids=",".join(str(i) for i in doc_ids if i),
            error_msg=None,
        )
        logger.info(f"smart_report success task_id={task_id}")
    except Exception as e:
        logger.exception(f"smart_report failed task_id={task_id}")
        _set_task(
            task_id,
            status="failed",
            error_msg=str(e)[:900],
            progress_json={"step": 0, "total": 5, "name": "失败", "message": str(e)[:200]},
        )


def create_and_start(
    *,
    stock_code: str,
    stock_name: str = "",
    scene: str = "stock_deep",
    doc_id: int | None = None,
) -> dict[str, Any]:
    _ensure_table()
    code = (stock_code or "").strip().upper()
    if not code:
        raise ValueError("请填写股票代码")
    scene = (scene or "stock_deep").strip()
    if scene not in {s["value"] for s in SCENE_OPTIONS}:
        raise ValueError(f"不支持的场景: {scene}")

    # 若指定文档，校验就绪
    if doc_id:
        doc = rag_service.get_document(doc_id)
        if doc.get("status") != "ready":
            raise ValueError(f"文档尚未就绪: {doc.get('status')}")
        if not stock_name:
            stock_name = doc.get("stock_name") or ""

    task_id = execute_insert(
        """
        INSERT INTO trade_smart_report
            (stock_code, stock_name, scene, status, progress_json, doc_ids, model)
        VALUES (%s, %s, %s, 'pending', %s, %s, %s)
        """,
        (
            code,
            (stock_name or "").strip(),
            scene,
            json.dumps(
                {"step": 0, "total": 5, "name": "排队", "message": "任务已创建"},
                ensure_ascii=False,
            ),
            str(doc_id) if doc_id else "",
            get_settings().deepseek_model or "",
        ),
    )
    if not task_id:
        raise ValueError("创建任务失败")

    thread = threading.Thread(target=_run_task, args=(task_id,), daemon=True)
    thread.start()
    return get_task(task_id)
