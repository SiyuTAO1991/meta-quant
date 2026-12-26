# -*- coding: utf-8 -*-
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, Field


class ApiResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: Any = None


class PageResult(BaseModel):
    total: int = 0
    page: int = 1
    size: int = 20
    items: list[Any] = Field(default_factory=list)


# ---------- 行情 ----------
class StockDailyRequest(BaseModel):
    ts_code: str = Field(..., description="如 600519.SH")
    start_date: str = Field(..., description="YYYYMMDD")
    end_date: str = Field(..., description="YYYYMMDD")


class IndexDailyRequest(BaseModel):
    index_code: str = "000001.SH"
    start_date: str
    end_date: str


class StockConceptRequest(BaseModel):
    ts_code: str


class DailyBarItem(BaseModel):
    stock_code: str
    trade_date: date | str
    open_price: Optional[float] = None
    high_price: Optional[float] = None
    low_price: Optional[float] = None
    close_price: Optional[float] = None
    volume: Optional[int] = None
    amount: Optional[float] = None
    turnover_rate: Optional[float] = None


# ---------- 财务 ----------
class FinanceIndicatorRequest(BaseModel):
    ts_code: str
    start_year: int = 2020
    end_year: int = 2026
    report_type: int = 1


class FinanceStatementRequest(BaseModel):
    ts_code: str
    period: str = Field(..., description="如 20260630")


class FinanceCompareRequest(BaseModel):
    ts_codes: list[str]
    year: int = 2025


# ---------- 宏观 ----------
class MacroListRequest(BaseModel):
    indicator_type: str = ""
    page: int = 1
    size: int = 20


class MacroTrendRequest(BaseModel):
    indicator_code: str = "CPI"
    start_date: str = "20240101"
    end_date: str = "20260801"


# ---------- 新闻 ----------
class NewsStockRequest(BaseModel):
    ts_code: str
    keyword: str = ""
    start_date: str = ""
    page: int = 1
    size: int = 20


class NewsHotRequest(BaseModel):
    page: int = 1
    size: int = 20


class NewsDetailRequest(BaseModel):
    news_id: int


# ---------- 研报 ----------
class ReportListRequest(BaseModel):
    ts_code: str
    org: str = ""
    rating: str = ""
    page: int = 1
    size: int = 20


class ReportDetailRequest(BaseModel):
    report_id: int


# ---------- 日历 ----------
class CalendarListRequest(BaseModel):
    start_date: str
    end_date: str
    level: str = ""
    page: int = 1
    size: int = 20


class CalendarTodayRequest(BaseModel):
    level: str = ""
    page: int = 1
    size: int = 20


# ---------- 催化剂 ----------
class CatalystEventRequest(BaseModel):
    ts_code: str = ""
    event_type: str = ""
    start_date: str = ""
    end_date: str = ""
    level: str = "high"


class CatalystTodayRequest(BaseModel):
    level: str = "high"


# ---------- 采集任务 ----------
class CrawlTriggerRequest(BaseModel):
    task_id: str
    ts_codes: str = ""
    start_date: str = ""
    end_date: str = ""


class CrawlLogRequest(BaseModel):
    task_id: str = ""
    start_date: str = ""
    page: int = 1
    size: int = 30


class CrawlRetryRequest(BaseModel):
    log_id: int


# ---------- 策略 / 回测 ----------
class StrategyListRequest(BaseModel):
    page: int = 1
    page_size: int = 50


class StrategyDetailRequest(BaseModel):
    strategy_key: str = Field(..., description="策略唯一标识，如 double_ma")


class BacktestRunRequest(BaseModel):
    stock_list: list[str] = Field(..., min_length=1)
    start_date: str = Field(..., description="YYYY-MM-DD 或 YYYYMMDD")
    end_date: str = Field(..., description="YYYY-MM-DD 或 YYYYMMDD")
    strategy_key: str
    strategy_params: dict[str, Any] = Field(default_factory=dict)
    cash: float = 100000
    commission: float = 0.0003
    enable_stamp_tax: bool = True
    plot_curve: bool = True


class BacktestReportRequest(BaseModel):
    backtest_id: int


class ChanAnalyzeRequest(BaseModel):
    ts_code: str = Field(..., description="如 600519.SH")
    start_date: str = Field(..., description="YYYY-MM-DD 或 YYYYMMDD")
    end_date: str = Field(..., description="YYYY-MM-DD 或 YYYYMMDD")
    config: dict[str, Any] = Field(default_factory=dict)


class FactorValidateRequest(BaseModel):
    stock_codes: str = Field(..., description="逗号分隔股票代码，如 600519.SH,000001.SZ")


class FactorEvaluateRequest(BaseModel):
    universe: str = Field("all", description="all=全A股 / custom=部分A股")
    stock_codes: str = Field("", description="部分A股时必填")
    start_date: str = Field(..., description="评价起始日 YYYY-MM-DD / YYYYMMDD")
    end_date: str = Field(..., description="评价结束日")
    holding_days: int = Field(20, description="调仓周期：5/10/20/60")
    category: str = Field("全部", description="因子分类筛选")
    sort_by: str = Field("abs_ir", description="排序字段")
    keyword: str = Field("", description="因子名/代码搜索")


class FeatureEngineeringRequest(BaseModel):
    stock_codes: str = Field(
        "",
        description="逗号分隔；留空则用默认池 600519/688981/000001/300750",
    )
    start_date: str = Field(..., description="YYYY-MM-DD 或 YYYYMMDD")
    end_date: str = Field(..., description="YYYY-MM-DD 或 YYYYMMDD")
    min_bars: int = Field(120, ge=20, le=2000, description="单票最少交易日")
    include_fundamental: bool = True
    neutralize_factor: str = Field("momentum_20d", description="中性化演示因子")
    neutralize_all: bool = Field(False, description="是否对全部特征列做中性化")
    corr_threshold: float = Field(0.8, ge=0.5, le=0.99)
    industry_map: dict[str, str] = Field(default_factory=dict, description="可选行业覆盖")


class XgboostParams(BaseModel):
    n_estimators: int = Field(200, ge=10, le=2000)
    max_depth: int = Field(5, ge=1, le=16)
    learning_rate: float = Field(0.05, gt=0, le=1)
    subsample: float = Field(0.8, gt=0, le=1)
    colsample_bytree: float = Field(0.8, gt=0, le=1)
    min_child_weight: float = Field(10, ge=0)
    reg_alpha: float = Field(0.1, ge=0)
    reg_lambda: float = Field(1.0, ge=0)
    random_state: int = Field(42, ge=0)
    eval_metric: str = "logloss"
    verbosity: int = Field(0, ge=0, le=3)
    use_label_encoder: bool = False


class XgboostPredictRequest(BaseModel):
    stock_codes: str = Field("600519.SH,688981.SH", description="逗号分隔")
    start_date: str = Field("2023-01-01")
    end_date: str = Field("2025-12-31")
    label_horizon: int = Field(1, ge=1, le=20, description="未来第 N 个交易日涨跌")
    min_bars: int = Field(120, ge=60, le=2000)
    train_days: int = Field(120, ge=30, le=1000, description="滚动训练窗口")
    retrain_interval: int = Field(20, ge=1, le=250, description="重训间隔交易日")
    feature_cols: list[str] = Field(default_factory=list, description="X 列；空则全部技术因子")
    xgb_params: XgboostParams = Field(default_factory=XgboostParams)


class LightgbmParams(BaseModel):
    n_estimators: int = Field(200, ge=10, le=2000)
    max_depth: int = Field(5, ge=1, le=16)
    learning_rate: float = Field(0.05, gt=0, le=1)
    num_leaves: int = Field(31, ge=2, le=256)
    subsample: float = Field(0.8, gt=0, le=1)
    colsample_bytree: float = Field(0.8, gt=0, le=1)
    min_child_samples: int = Field(20, ge=1, le=200)
    reg_alpha: float = Field(0.1, ge=0)
    reg_lambda: float = Field(1.0, ge=0)
    random_state: int = Field(42, ge=0)
    verbose: int = Field(-1, ge=-1, le=2)


class LightgbmPredictRequest(BaseModel):
    stock_codes: str = Field("600519.SH,688981.SH", description="逗号分隔")
    start_date: str = Field("2023-01-01")
    end_date: str = Field("2025-12-31")
    label_horizon: int = Field(1, ge=1, le=20, description="未来第 N 个交易日涨跌")
    min_bars: int = Field(120, ge=60, le=2000)
    train_days: int = Field(120, ge=30, le=1000, description="滚动训练窗口")
    retrain_interval: int = Field(20, ge=1, le=250, description="重训间隔交易日")
    feature_cols: list[str] = Field(default_factory=list, description="X 列；空则全部技术因子")
    lgb_params: LightgbmParams = Field(default_factory=LightgbmParams)


class FactorResultListRequest(BaseModel):
    page: int = Field(1, ge=1)
    size: int = Field(10, ge=1, le=100, description="每页因子结果行数，默认10")


class MultiFactorWeightItem(BaseModel):
    code: str
    weight: float = 0.1
    direction: int = 1
    enabled: bool = True


class MultiFactorBacktestRequest(BaseModel):
    universe: str = Field("all", description="all=全A股 / custom=部分A股；股票代码为空时强制全A")
    stock_codes: str = Field("", description="逗号分隔；留空则默认全部A股")
    start_date: str = Field(..., description="回测起始日 YYYY-MM-DD / YYYYMMDD")
    end_date: str = Field(..., description="回测结束日")
    top_n: int = Field(10, ge=1, le=100, description="每期持仓 Top-N")
    cash: float = Field(1_000_000, ge=1000, description="初始资金")
    max_stocks: int = Field(800, ge=50, le=3000, description="全A股股票池上限")
    holding_days: int = Field(
        0,
        description="调仓周期：5/10/20/60=交易日；0=月末调仓",
    )
    factor_weights: list[MultiFactorWeightItem] = Field(
        default_factory=list,
        description="因子权重配置；空则用默认8因子",
    )


class RagDocListRequest(BaseModel):
    stock_code: str = Field("", description="可选，按股票筛选")
    page: int = Field(1, ge=1)
    size: int = Field(20, ge=1, le=100)


class RagDocDetailRequest(BaseModel):
    doc_id: int = Field(..., ge=1)


class RagAskRequest(BaseModel):
    doc_id: int = Field(..., ge=1)
    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int | None = Field(None, ge=1, le=20)


class RagSearchRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    stock_code: str = Field("", description="按股票检索已就绪财报")
    doc_id: int | None = Field(None, ge=1, description="限定某一文档")
    top_k: int | None = Field(None, ge=1, le=20)


class DbQueryRequest(BaseModel):
    sql: str = Field(..., min_length=6, max_length=4000, description="只读 SELECT")
    limit: int = Field(50, ge=1, le=200)


class SmartReportGenerateRequest(BaseModel):
    stock_code: str = Field(..., min_length=1, description="如 600519.SH")
    stock_name: str = Field("", description="股票名称，可选")
    scene: str = Field("stock_deep", description="stock_deep/quarterly")
    doc_id: int | None = Field(None, ge=1, description="可选，限定某一财报文档")


class SmartReportTaskRequest(BaseModel):
    task_id: int = Field(..., ge=1)


class SmartReportListRequest(BaseModel):
    stock_code: str = Field("", description="可选筛选")
    page: int = Field(1, ge=1)
    size: int = Field(20, ge=1, le=100)


# ---------- RL 交易 ----------
class RlEnvSmokeRequest(BaseModel):
    stock_code: str = Field("000001.SZ")
    start_date: str = Field("2026-01-01")
    end_date: str = Field("2026-12-31")
    lookback: int = Field(5, ge=1, le=60)
    norm_window: int = Field(60, ge=20, le=500)
    commission: float = Field(0.00015, ge=0, le=0.01)
    stamp_tax: float = Field(0.0005, ge=0, le=0.01)
    initial_cash: float = Field(1_000_000, ge=10000)
    seed: int = Field(42, ge=0)


class RlTrainRequest(BaseModel):
    stock_code: str = Field("000001.SZ")
    start_date: str = Field("2026-01-01")
    end_date: str = Field("2026-12-31")
    lookback: int = Field(5, ge=1, le=60)
    norm_window: int = Field(60, ge=20, le=500)
    episodes: int = Field(50, ge=10, le=500)
    commission: float = Field(0.00015, ge=0, le=0.01)
    stamp_tax: float = Field(0.0005, ge=0, le=0.01)
    initial_cash: float = Field(1_000_000, ge=10000)
    gamma: float = Field(0.99, gt=0, le=1)
    lr: float = Field(1e-3, gt=0, le=1)
    epsilon_start: float = Field(1.0, ge=0, le=1)
    epsilon_end: float = Field(0.01, ge=0, le=1)
    epsilon_decay: float = Field(0.995, gt=0, le=1)


class RlBacktestRequest(BaseModel):
    stock_code: str = Field("000001.SZ")
    start_date: str = Field("2026-06-01")
    end_date: str = Field("2026-12-31")
    model_job_id: str = Field("", description="DQN 训练任务 job_id")
    model_path: str = Field("", description="可选，直接指定模型路径")
    lookback: int = Field(5, ge=1, le=60)
    norm_window: int = Field(60, ge=20, le=500)
    commission: float = Field(0.00015, ge=0, le=0.01)
    stamp_tax: float = Field(0.0005, ge=0, le=0.01)
    initial_cash: float = Field(1_000_000, ge=10000)


class RlExecCompareRequest(BaseModel):
    stock_code: str = Field("000001.SZ")
    start_date: str = Field("2026-01-01")
    end_date: str = Field("2026-12-31")
    total_order: int = Field(100000, ge=1000, le=10_000_000)
    num_steps: int = Field(48, ge=8, le=96)
    eval_episodes: int = Field(30, ge=10, le=200)
    ppo_timesteps: int = Field(8000, ge=2000, le=100000)
    train_ppo: bool = True
    impact_eta: float = Field(0.1, ge=0, le=2)
    impact_gamma: float = Field(0.05, ge=0, le=2)


class RlJobQueryRequest(BaseModel):
    job_id: str = Field(..., min_length=8)


class RlJobListRequest(BaseModel):
    job_type: str = Field("", description="可选过滤")
    limit: int = Field(30, ge=1, le=100)


class RlModelListRequest(BaseModel):
    stock_code: str = Field("", description="可选按股票过滤")


def serialize_row(row: dict) -> dict:
    """将 Decimal/datetime 转为可 JSON 序列化类型。"""
    out = {}
    for k, v in row.items():
        if isinstance(v, Decimal):
            out[k] = float(v)
        elif isinstance(v, (datetime, date)):
            out[k] = v.isoformat()
        else:
            out[k] = v
    return out
