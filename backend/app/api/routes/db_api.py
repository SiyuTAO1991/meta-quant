# -*- coding: utf-8 -*-
"""只读库表查询 API。"""
from fastapi import APIRouter, HTTPException

from app.schemas.common import ApiResponse, DbQueryRequest
from app.services import db_query_service

router = APIRouter()


@router.post("/db/schema", response_model=ApiResponse)
def db_schema():
    try:
        return ApiResponse(data=db_query_service.describe_schema())
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/db/query", response_model=ApiResponse)
def db_query(body: DbQueryRequest):
    try:
        data = db_query_service.run_select(body.sql, body.limit)
        return ApiResponse(data=data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
