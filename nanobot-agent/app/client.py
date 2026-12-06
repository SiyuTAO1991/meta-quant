# -*- coding: utf-8 -*-
"""调用 Meta Quant backend FastAPI。"""
from __future__ import annotations

from typing import Any

import httpx

from app.config import get_settings


class QuantApiError(RuntimeError):
    pass


class QuantClient:
    def __init__(self) -> None:
        self.base = get_settings().quant_api_base.rstrip("/")

    async def request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        timeout: float = 30.0,
    ) -> Any:
        url = f"{self.base}{path}"
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.request(method, url, json=json)
        if resp.status_code >= 400:
            detail = resp.text
            try:
                payload = resp.json()
                detail = payload.get("detail") or payload.get("message") or detail
            except Exception:
                pass
            raise QuantApiError(f"{path} HTTP {resp.status_code}: {detail}")
        payload = resp.json()
        if isinstance(payload, dict) and payload.get("code") not in (None, 0):
            raise QuantApiError(str(payload.get("message") or payload))
        if isinstance(payload, dict) and "data" in payload:
            return payload.get("data")
        return payload

    async def get(self, path: str, timeout: float = 15.0) -> Any:
        return await self.request("GET", path, timeout=timeout)

    async def post(self, path: str, body: dict[str, Any] | None = None, timeout: float = 30.0) -> Any:
        return await self.request("POST", path, json=body or {}, timeout=timeout)

    async def health(self) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=8.0) as client:
            resp = await client.get(f"{self.base}/health")
            resp.raise_for_status()
            return resp.json()


client = QuantClient()
