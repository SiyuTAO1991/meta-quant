# -*- coding: utf-8 -*-
"""研报 Markdown 模板。"""
from __future__ import annotations

from datetime import datetime

REPORT_TEMPLATE = """# {stock_name}（{stock_code}）- 深度分析报告

> **分析框架**: 国泰君安"五步法"
> **场景**: {scene_label}
> **生成时间**: {analysis_date}
> **分析模型**: {model}
> **数据来源**: {data_sources}

---

## 目录

1. [信息差分析](#1-信息差分析)
2. [逻辑差分析](#2-逻辑差分析)
3. [预期差分析](#3-预期差分析)
4. [催化剂识别](#4-催化剂识别)
5. [投资结论](#5-投资结论)
6. [风险提示](#6-风险提示)
7. [免责声明](#7-免责声明)

---

{steps_content}

---

## 6. 风险提示

- 本报告基于公开数据与 AI 分析生成，结论可能存在偏差
- 财报与新闻数据可能滞后，不代表公司当前经营状况
- 市场环境与政策变化可能导致分析假设不再成立
- AI 模型无法完全替代专业分析师判断

---

## 7. 免责声明

本报告由 Meta Quant 智能研报自动生成，仅供学习和研究参考，**不构成任何投资建议**。

- 不保证信息的准确性和完整性
- 投资者据此操作，风险自担
- 在做出投资决策前，建议咨询专业投资顾问

---

*报告生成于 {generation_time}*
"""

STEP_SECTION_TEMPLATE = """## {step_num}. {step_title}

> 来源页码: {source_pages}

{analysis}

"""

STEP_TITLES = {
    "信息差": "信息差分析",
    "逻辑差": "逻辑差分析",
    "预期差": "预期差分析",
    "催化剂": "催化剂识别",
    "结论": "投资结论",
}

SCENE_LABELS = {
    "stock_deep": "个股深度",
    "quarterly": "季报速评",
}


def generate_markdown(analysis: dict) -> str:
    steps_content = ""
    for step_data in analysis.get("steps") or []:
        name = step_data.get("name", "")
        pages = step_data.get("source_pages") or []
        section = STEP_SECTION_TEMPLATE.format(
            step_num=step_data.get("step", ""),
            step_title=STEP_TITLES.get(name, name),
            source_pages=", ".join(str(p) for p in pages) if pages else "未标注",
            analysis=step_data.get("analysis") or "",
        )
        steps_content += section

    return REPORT_TEMPLATE.format(
        stock_name=analysis.get("stock_name") or analysis.get("stock_code") or "",
        stock_code=analysis.get("stock_code") or "",
        scene_label=SCENE_LABELS.get(analysis.get("scene", ""), analysis.get("scene", "")),
        analysis_date=analysis.get("analysis_date") or datetime.now().strftime("%Y-%m-%d"),
        model=analysis.get("model") or "",
        data_sources=analysis.get("data_sources") or "库内财务/新闻/行情 + 财报RAG",
        steps_content=steps_content,
        generation_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
