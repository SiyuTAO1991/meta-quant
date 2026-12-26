# -*- coding: utf-8 -*-
"""RL 交易 API。"""
from fastapi import APIRouter, HTTPException

from app.schemas.common import (
    ApiResponse,
    RlBacktestRequest,
    RlEnvSmokeRequest,
    RlExecCompareRequest,
    RlJobListRequest,
    RlJobQueryRequest,
    RlModelListRequest,
    RlTrainRequest,
)
from app.services import rl_service

router = APIRouter()


@router.post("/rl/meta", response_model=ApiResponse)
def rl_meta():
    return ApiResponse(data=rl_service.get_rl_meta())


@router.post("/rl/env/smoke", response_model=ApiResponse)
def rl_env_smoke(body: RlEnvSmokeRequest):
    try:
        data = rl_service.run_env_smoke(body.model_dump())
        return ApiResponse(data=data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rl/dqn/train", response_model=ApiResponse)
def rl_dqn_train(body: RlTrainRequest):
    try:
        data = rl_service.start_dqn_train(body.model_dump())
        return ApiResponse(data=data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rl/dqn/backtest", response_model=ApiResponse)
def rl_dqn_backtest(body: RlBacktestRequest):
    try:
        data = rl_service.run_dqn_backtest(body.model_dump())
        return ApiResponse(data=data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rl/execution/compare", response_model=ApiResponse)
def rl_exec_compare(body: RlExecCompareRequest):
    try:
        data = rl_service.start_exec_compare(body.model_dump())
        return ApiResponse(data=data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rl/jobs", response_model=ApiResponse)
def rl_jobs(body: RlJobListRequest):
    try:
        data = rl_service.list_jobs(job_type=body.job_type or "", limit=body.limit)
        return ApiResponse(data=data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rl/jobs/detail", response_model=ApiResponse)
def rl_job_detail(body: RlJobQueryRequest):
    try:
        data = rl_service.get_job(body.job_id)
        return ApiResponse(data=data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rl/models", response_model=ApiResponse)
def rl_models(body: RlModelListRequest):
    try:
        data = rl_service.list_models(stock_code=body.stock_code or "")
        return ApiResponse(data=data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
