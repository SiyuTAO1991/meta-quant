# -*- coding: utf-8 -*-
"""Nanobot 0.4.2 运行时。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from loguru import logger
from nanobot import Nanobot

from app.config import get_settings
from app.tools import build_tools

_BOT: Nanobot | None = None


def _register_tools(bot: Nanobot) -> None:
    registry = getattr(bot._loop, "tools", None)
    if registry is None:
        raise RuntimeError("当前 nanobot 运行时未暴露 tools 注册表")
    for tool in build_tools():
        registry.register(tool)
    logger.info("registered quant tools: {}", [t.name for t in build_tools()])


async def get_bot() -> Nanobot:
    global _BOT
    if _BOT is not None:
        return _BOT
    settings = get_settings()
    settings.workspace_path.mkdir(parents=True, exist_ok=True)
    (settings.workspace_path / "reports").mkdir(exist_ok=True)
    (settings.workspace_path / "memory").mkdir(exist_ok=True)
    bot = Nanobot.from_config(
        config_path=settings.config_path,
        workspace=settings.workspace_path,
        model_preset="quant",
    )
    _register_tools(bot)
    today = datetime.now().strftime("%Y-%m-%d")
    memory = (
        f"# MEMORY\n\n"
        f"- 今天日期：{today}\n"
        f"- 时区：Asia/Shanghai\n"
        f"- 数据通过 Meta Quant backend HTTP 接口获取，不要假设本地 CSV/MiniQMT。\n"
        f"- 常用代码：贵州茅台 600519.SH，五粮液 000858.SZ，中芯国际 688981.SH，"
        f"比亚迪 002594.SZ，宁德时代 300750.SZ。\n"
    )
    try:
        bot.memory.write(memory)
    except Exception as exc:
        logger.warning("write memory skipped: {}", exc)
    _BOT = bot
    logger.info("nanobot ready model={} workspace={}", bot.runtime.model, bot.runtime.workspace)
    return bot


async def close_bot() -> None:
    global _BOT
    if _BOT is not None:
        await _BOT.aclose()
        _BOT = None


def bot_meta() -> dict[str, Any]:
    settings = get_settings()
    bot = _BOT
    return {
        "ready": bot is not None,
        "model": getattr(getattr(bot, "runtime", None), "model", settings.deepseek_model),
        "workspace": str(settings.workspace_path),
        "quant_api_base": settings.quant_api_base,
        "skills": sorted(p.name for p in (settings.workspace_path / "skills").glob("*") if p.is_dir()),
    }
