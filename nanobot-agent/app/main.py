# -*- coding: utf-8 -*-
"""量化助手独立 FastAPI 服务。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from loguru import logger
from pydantic import BaseModel, Field

from app.config import get_settings
from app.runtime import close_bot, get_bot
from app import service


class SessionKeyBody(BaseModel):
    session_key: str = ""


class ChatBody(BaseModel):
    message: str = Field(..., min_length=1)
    session_key: str = ""


class ConfirmBody(BaseModel):
    action_id: str
    approved: bool = True


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    logger.info("starting nanobot-agent on {}", settings.agent_port)
    try:
        await get_bot()
    except Exception as exc:
        logger.exception("nanobot init failed: {}", exc)
    yield
    await close_bot()
    logger.info("nanobot-agent shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Meta Quant Agent", version="0.4.2", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/agent/health")
    async def health():
        try:
            meta = await service.get_meta()
            return {"status": "up" if meta.get("ready") else "degraded", **meta}
        except Exception as exc:
            return {"status": "down", "error": str(exc)}

    @app.post("/agent/meta")
    async def meta():
        return {"code": 0, "message": "ok", "data": await service.get_meta()}

    @app.post("/agent/sessions/list")
    async def sessions_list():
        return {"code": 0, "message": "ok", "data": await service.list_sessions()}

    @app.post("/agent/sessions/create")
    async def sessions_create():
        return {"code": 0, "message": "ok", "data": await service.create_session()}

    @app.post("/agent/sessions/history")
    async def sessions_history(body: SessionKeyBody):
        return {"code": 0, "message": "ok", "data": await service.session_history(body.session_key)}

    @app.post("/agent/sessions/delete")
    async def sessions_delete(body: SessionKeyBody):
        return {"code": 0, "message": "ok", "data": await service.delete_session(body.session_key)}

    @app.post("/agent/chat/stream")
    async def chat_stream(body: ChatBody):
        return StreamingResponse(
            service.stream_chat(body.message, body.session_key),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/agent/chat/stop")
    async def chat_stop(body: SessionKeyBody):
        return {"code": 0, "message": "ok", "data": await service.stop_chat(body.session_key)}

    @app.post("/agent/pending/list")
    async def pending_list(body: SessionKeyBody):
        from app.pending import list_pending

        return {"code": 0, "message": "ok", "data": list_pending(body.session_key)}

    @app.post("/agent/confirm")
    async def confirm(body: ConfirmBody):
        try:
            data = await service.confirm_action(body.action_id, body.approved)
            return {"code": 0, "message": "ok", "data": data}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc))

    @app.post("/agent/reports")
    async def reports():
        return {"code": 0, "message": "ok", "data": await service.list_reports()}

    return app


app = create_app()
