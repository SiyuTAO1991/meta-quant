# -*- coding: utf-8 -*-
"""五步法编排流水线。"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Callable

from loguru import logger

from app.config import get_settings
from app.rag.llm import chat_completion
from app.smart_report.context import gather_rag_for_step, gather_structured_context
from app.smart_report.prompts import ANALYST_SYSTEM, FIVE_STEP_CONFIG
from app.smart_report.templates import generate_markdown


ProgressCb = Callable[[dict[str, Any]], None]


def run_five_step_pipeline(
    *,
    stock_code: str,
    stock_name: str = "",
    scene: str = "stock_deep",
    doc_id: int | None = None,
    years: int = 5,
    on_progress: ProgressCb | None = None,
) -> dict[str, Any]:
    """
    执行五步法分析并生成 Markdown。

    Returns:
        stock_code/name/scene/model/steps/report_md/data_sources/...
    """
    code = (stock_code or "").strip().upper()
    if not code:
        raise ValueError("请填写股票代码")
    name = (stock_name or "").strip() or code
    scene = scene or "stock_deep"
    s = get_settings()
    model = s.deepseek_model or "deepseek-flash"

    def _progress(payload: dict[str, Any]) -> None:
        if on_progress:
            try:
                on_progress(payload)
            except Exception as e:
                logger.warning(f"smart_report progress callback error: {e}")

    _progress({"step": 0, "total": 5, "name": "采集", "message": "正在汇总财务/新闻/行情/预期…"})
    structured = gather_structured_context(code, name, years=years)
    extra_context = structured["extra_context"]
    data_sources = [structured["data_sources"]] if structured.get("data_sources") else []

    steps_out: list[dict[str, Any]] = []
    previous = ""
    all_pages: list[Any] = []
    all_doc_ids: set[int] = set()
    rag_used = False

    for cfg in FIVE_STEP_CONFIG:
        step_num = cfg["step"]
        step_name = cfg["name"]
        _progress(
            {
                "step": step_num,
                "total": 5,
                "name": step_name,
                "message": f"正在分析第 {step_num} 步：{step_name}",
            }
        )
        retrieved = gather_rag_for_step(
            code,
            name,
            cfg["rag_query"],
            doc_id=doc_id,
            top_k=6,
        )
        context = retrieved.get("context") or "（未检索到相关财报片段；将主要依赖结构化数据）"
        if retrieved.get("context"):
            rag_used = True
        for d in retrieved.get("docs") or []:
            if d.get("id"):
                all_doc_ids.add(int(d["id"]))
        pages = []
        for src in retrieved.get("sources") or []:
            p = src.get("page")
            if p is not None and p != "未知":
                pages.append(p)
                all_pages.append(p)

        prompt = cfg["prompt_template"].format(
            stock_name=name,
            context=context,
            extra_context=extra_context,
            previous_analysis=previous if previous else "（这是第一步分析，无前置分析结果）",
        )
        analysis = chat_completion(
            prompt,
            system=ANALYST_SYSTEM,
            temperature=0.3,
            max_tokens=4096,
        )
        step_result = {
            "step": step_num,
            "name": step_name,
            "name_en": cfg["name_en"],
            "analysis": analysis,
            "source_pages": sorted({str(p) for p in pages}),
            "rag_query": f"{name} {cfg['rag_query']}",
        }
        steps_out.append(step_result)
        previous = (previous + "\n\n" if previous else "") + f"### Step{step_num} {step_name}\n{analysis}"

    if rag_used:
        data_sources.append("财报RAG")
    if scene == "quarterly":
        data_sources.append("季报速评场景")
    if doc_id:
        all_doc_ids.add(int(doc_id))

    analysis_payload = {
        "stock_code": code,
        "stock_name": name,
        "scene": scene,
        "analysis_date": datetime.now().strftime("%Y-%m-%d"),
        "model": model,
        "steps": steps_out,
        "all_source_pages": sorted({str(p) for p in all_pages}),
        "data_sources": " + ".join(data_sources) if data_sources else "公开数据",
    }
    report_md = generate_markdown(analysis_payload)
    _progress({"step": 5, "total": 5, "name": "完成", "message": "研报生成完成"})
    return {
        **analysis_payload,
        "report_md": report_md,
        "doc_ids": sorted(all_doc_ids),
    }
