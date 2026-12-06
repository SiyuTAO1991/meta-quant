# -*- coding: utf-8 -*-
"""量化助手配置：优先读取 backend/.env。"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

AGENT_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = AGENT_DIR.parent
BACKEND_ENV = REPO_DIR / "backend" / ".env"
AGENT_ENV = AGENT_DIR / ".env"

if BACKEND_ENV.exists():
    load_dotenv(BACKEND_ENV, override=False)
if AGENT_ENV.exists():
    load_dotenv(AGENT_ENV, override=True)


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"
    tavily_api_key: str = ""

    quant_api_base: str = "http://127.0.0.1:8000"
    agent_host: str = "0.0.0.0"
    agent_port: int = 8010
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def config_path(self) -> Path:
        return AGENT_DIR / "home" / "config.json"

    @property
    def workspace_path(self) -> Path:
        return AGENT_DIR / "workspace"


@lru_cache
def get_settings() -> AgentSettings:
    settings = AgentSettings()
    if settings.deepseek_api_key:
        os.environ.setdefault("DEEPSEEK_API_KEY", settings.deepseek_api_key)
    if settings.tavily_api_key:
        os.environ.setdefault("TAVILY_API_KEY", settings.tavily_api_key)
    return settings
