# -*- coding: utf-8 -*-
"""智能研报 API。"""
from fastapi import APIRouter, HTTPException

from app.schemas.common import (
    ApiResponse,
    SmartReportGenerateRequest,
    SmartReportListRequest,
    SmartReportTaskRequest,
)
from app.services import smart_report_service

router = APIRouter()


@router.post("/smart-report/meta", response_model=ApiResponse)
def smart_report_meta():
    return ApiResponse(data=smart_report_service.get_meta())


@router.post("/smart-report/generate", response_model=ApiResponse)
def smart_report_generate(body: SmartReportGenerateRequest):
    try:
        data = smart_report_service.create_and_start(
            stock_code=body.stock_code,
            stock_name=body.stock_name,
            scene=body.scene,
            doc_id=body.doc_id,
        )
        return ApiResponse(data=data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/smart-report/task", response_model=ApiResponse)
def smart_report_task(body: SmartReportTaskRequest):
    try:
        return ApiResponse(data=smart_report_service.get_task(body.task_id))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/smart-report/list", response_model=ApiResponse)
def smart_report_list(body: SmartReportListRequest):
    try:
        data = smart_report_service.list_tasks(body.stock_code, body.page, body.size)
        return ApiResponse(data=data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
