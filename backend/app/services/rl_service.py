# -*- coding: utf-8 -*-
"""RL 交易服务：环境验证 / DQN 训练 / 择时回测 / PPO 拆单对比。"""
from __future__ import annotations

import json
import threading
import uuid
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from loguru import logger

from app.config import BASE_DIR
from app.database import execute_query, execute_update
from app.rl.agents.baselines import TWAPStrategy, VWAPStrategy
from app.rl.agents.dqn import DQNAgent
from app.rl.data import load_stock_ohlcv
from app.rl.envs.order_execution_env import OrderExecutionEnv
from app.rl.envs.stock_trading_env import MACD_WARMUP, OBS_FEATURES, OBS_VERSION, StockTradingEnv
from app.rl.evaluation import (
    buy_hold_navs,
    calc_nav_metrics,
    run_timing_backtest,
    summarize_exec_results,
)
from app.schemas.common import serialize_row
from app.utils import normalize_date

MODEL_ROOT = BASE_DIR / "models" / "rl"
DEFAULT_STOCK = "000001.SZ"
DEFAULT_START = "2026-01-01"
DEFAULT_END = "2026-12-31"
DEFAULT_COMMISSION = 0.00015
DEFAULT_STAMP_TAX = 0.0005
DEFAULT_INITIAL_CASH = 1_000_000.0


def _clamp_windows(df_len: int, lookback: int, norm_window: int) -> tuple[int, int]:
    """按可用日线自动收紧 lookback / norm_window，避免短样本直接失败。"""
    lookback = max(1, min(int(lookback), 60))
    # 至少留出 lookback + 5 根用于交易步进
    max_norm = max(20, df_len - lookback - 5)
    norm_window = max(20, min(int(norm_window), max_norm))
    if norm_window + lookback + 2 > df_len:
        raise ValueError(
            f"日线过短：当前 {df_len} 根，至少需要约 {lookback + 22} 根；请扩大采集区间"
        )
    return lookback, norm_window

_table_ready = False
_job_lock = threading.Lock()


def _ensure_tables() -> None:
    global _table_ready
    if _table_ready:
        return
    execute_update(
        """
        CREATE TABLE IF NOT EXISTS trade_rl_job (
            id BIGINT AUTO_INCREMENT PRIMARY KEY,
            job_id VARCHAR(64) NOT NULL,
            job_type VARCHAR(32) NOT NULL COMMENT 'env_smoke/dqn_train/dqn_backtest/ppo_train/exec_compare',
            stock_code VARCHAR(32) NOT NULL,
            status VARCHAR(20) NOT NULL DEFAULT 'pending',
            progress INT NOT NULL DEFAULT 0,
            message VARCHAR(1000) DEFAULT '',
            params_json JSON,
            metrics_json JSON,
            result_json JSON,
            model_path VARCHAR(500) DEFAULT '',
            error_msg TEXT,
            create_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
            update_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            finish_time DATETIME NULL,
            UNIQUE KEY uk_rl_job_id (job_id),
            KEY idx_rl_job_type (job_type),
            KEY idx_rl_job_status (status)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )
    # 进程重启后清理残留 running 任务
    execute_update(
        """
        UPDATE trade_rl_job
        SET status='failed', message='服务重启，任务中断', error_msg='interrupted by restart',
            finish_time=NOW()
        WHERE status IN ('pending', 'running')
        """
    )
    MODEL_ROOT.mkdir(parents=True, exist_ok=True)
    _table_ready = True


def get_rl_meta() -> dict[str, Any]:
    _ensure_tables()
    return {
        "default_stock_code": DEFAULT_STOCK,
        "default_start_date": DEFAULT_START,
        "default_end_date": DEFAULT_END,
        "default_commission": DEFAULT_COMMISSION,
        "default_stamp_tax": DEFAULT_STAMP_TAX,
        "default_initial_cash": DEFAULT_INITIAL_CASH,
        "default_lookback": 5,
        "default_norm_window": 60,
        "default_episodes": 50,
        "default_ppo_timesteps": 20000,
        "default_total_order": 100000,
        "default_num_steps": 48,
        "default_eval_episodes": 50,
        "job_types": [
            "env_smoke",
            "dqn_train",
            "dqn_backtest",
            "ppo_train",
            "exec_compare",
        ],
        "tabs": [
            {"key": "env", "title": "环境验证"},
            {"key": "train", "title": "DQN择时训练"},
            {"key": "backtest", "title": "择时回测"},
            {"key": "execution", "title": "智能拆单"},
        ],
    }


def _create_job(job_type: str, stock_code: str, params: dict) -> str:
    _ensure_tables()
    job_id = uuid.uuid4().hex
    execute_update(
        """
        INSERT INTO trade_rl_job (job_id, job_type, stock_code, status, progress, message, params_json)
        VALUES (%s, %s, %s, 'pending', 0, %s, %s)
        """,
        (
            job_id,
            job_type,
            stock_code,
            "已创建",
            json.dumps(params, ensure_ascii=False),
        ),
    )
    return job_id


def _update_job(
    job_id: str,
    *,
    status: str | None = None,
    progress: int | None = None,
    message: str | None = None,
    metrics: dict | None = None,
    result: dict | None = None,
    model_path: str | None = None,
    error_msg: str | None = None,
    finished: bool = False,
) -> None:
    sets = ["update_time=NOW()"]
    params: list[Any] = []
    if status is not None:
        sets.append("status=%s")
        params.append(status)
    if progress is not None:
        sets.append("progress=%s")
        params.append(int(progress))
    if message is not None:
        sets.append("message=%s")
        params.append(message[:1000])
    if metrics is not None:
        sets.append("metrics_json=%s")
        params.append(json.dumps(metrics, ensure_ascii=False, default=float))
    if result is not None:
        sets.append("result_json=%s")
        params.append(json.dumps(result, ensure_ascii=False, default=float))
    if model_path is not None:
        sets.append("model_path=%s")
        params.append(model_path)
    if error_msg is not None:
        sets.append("error_msg=%s")
        params.append(error_msg[:2000])
    if finished:
        sets.append("finish_time=NOW()")
    params.append(job_id)
    execute_update(f"UPDATE trade_rl_job SET {', '.join(sets)} WHERE job_id=%s", tuple(params))


def get_job(job_id: str) -> dict[str, Any]:
    _ensure_tables()
    rows = execute_query("SELECT * FROM trade_rl_job WHERE job_id=%s", (job_id,))
    if not rows:
        raise ValueError(f"任务不存在: {job_id}")
    row = serialize_row(rows[0])
    for key in ("params_json", "metrics_json", "result_json"):
        val = row.get(key)
        if isinstance(val, str):
            try:
                row[key] = json.loads(val)
            except json.JSONDecodeError:
                pass
    return row


def list_jobs(job_type: str = "", limit: int = 30) -> list[dict[str, Any]]:
    _ensure_tables()
    if job_type:
        rows = execute_query(
            """
            SELECT job_id, job_type, stock_code, status, progress, message, model_path,
                   create_time, finish_time, params_json, metrics_json
            FROM trade_rl_job WHERE job_type=%s
            ORDER BY id DESC LIMIT %s
            """,
            (job_type, limit),
        )
    else:
        rows = execute_query(
            """
            SELECT job_id, job_type, stock_code, status, progress, message, model_path,
                   create_time, finish_time, params_json, metrics_json
            FROM trade_rl_job
            ORDER BY id DESC LIMIT %s
            """,
            (limit,),
        )
    out = []
    for r in rows:
        item = serialize_row(r)
        for key in ("params_json", "metrics_json"):
            val = item.get(key)
            if isinstance(val, str):
                try:
                    item[key] = json.loads(val)
                except json.JSONDecodeError:
                    pass
        out.append(item)
    return out


def list_models(stock_code: str = "") -> list[dict[str, Any]]:
    _ensure_tables()
    if stock_code:
        rows = execute_query(
            """
            SELECT job_id, stock_code, model_path, metrics_json, params_json, create_time, finish_time
            FROM trade_rl_job
            WHERE job_type='dqn_train' AND status='success' AND model_path<>''
              AND stock_code=%s
            ORDER BY id DESC LIMIT 50
            """,
            (stock_code,),
        )
    else:
        rows = execute_query(
            """
            SELECT job_id, stock_code, model_path, metrics_json, params_json, create_time, finish_time
            FROM trade_rl_job
            WHERE job_type='dqn_train' AND status='success' AND model_path<>''
            ORDER BY id DESC LIMIT 50
            """
        )
    out = []
    for r in rows:
        item = serialize_row(r)
        for key in ("params_json", "metrics_json"):
            val = item.get(key)
            if isinstance(val, str):
                try:
                    item[key] = json.loads(val)
                except json.JSONDecodeError:
                    pass
        params = item.get("params_json") if isinstance(item.get("params_json"), dict) else {}
        if int(params.get("obs_version") or 0) != OBS_VERSION:
            continue
        out.append(item)
    return out


def _require_current_obs(train_params: dict[str, Any]) -> None:
    if int(train_params.get("obs_version") or 0) != OBS_VERSION:
        raise ValueError("该模型的观测特征已过期，请重新训练后再回测")


def _downsample(values: list, max_points: int = 400) -> list:
    if len(values) <= max_points:
        return values
    step = max(1, len(values) // max_points)
    return values[::step]


def run_env_smoke(params: dict[str, Any]) -> dict[str, Any]:
    stock_code = params.get("stock_code") or DEFAULT_STOCK
    start_date = params.get("start_date") or DEFAULT_START
    end_date = params.get("end_date") or DEFAULT_END
    lookback = int(params.get("lookback") or 5)
    norm_window = int(params.get("norm_window") or 252)
    commission = float(params.get("commission") or DEFAULT_COMMISSION)
    stamp_tax = float(params.get("stamp_tax") or DEFAULT_STAMP_TAX)
    initial_cash = float(params.get("initial_cash") or DEFAULT_INITIAL_CASH)
    seed = int(params.get("seed") or 42)

    df = load_stock_ohlcv(stock_code, start_date, end_date)
    lookback, norm_window = _clamp_windows(len(df), lookback, norm_window)
    env = StockTradingEnv(
        df,
        lookback=lookback,
        norm_window=norm_window,
        commission=commission,
        stamp_tax=stamp_tax,
        initial_cash=initial_cash,
    )
    rng = np.random.default_rng(seed)
    obs, _ = env.reset(seed=seed)
    total_reward = 0.0
    steps = 0
    while True:
        action = int(rng.integers(0, env.action_space.n))
        obs, reward, terminated, truncated, _ = env.step(action)
        total_reward += float(reward)
        steps += 1
        if terminated or truncated:
            break

    nav = env.get_nav()
    ret = (nav - env.initial_cash) / env.initial_cash
    h = env.history
    return {
        "stock_code": stock_code,
        "bars": len(df),
        "start": str(df.index[0].date()),
        "end": str(df.index[-1].date()),
        "steps": steps,
        "total_reward": float(total_reward),
        "final_nav": float(nav),
        "return": float(ret),
        "observation_dim": int(env.observation_space.shape[0]),
        "action_dim": int(env.action_space.n),
        "valid_range": [int(env.start_idx), int(env.end_idx)],
        "trajectory": {
            "steps": _downsample(h["step"]),
            "prices": _downsample([float(x) for x in h["price"]]),
            "actions": _downsample([int(x) for x in h["action"]]),
            "navs": _downsample([float(x) for x in h["nav"]]),
        },
    }


def _run_dqn_train_job(job_id: str, params: dict[str, Any]) -> None:
    try:
        logger.info(f"rl dqn train start job={job_id}")
        _update_job(job_id, status="running", progress=1, message="加载日线数据")
        stock_code = params.get("stock_code") or DEFAULT_STOCK
        start_date = params.get("start_date") or DEFAULT_START
        end_date = params.get("end_date") or DEFAULT_END
        lookback = int(params.get("lookback") or 5)
        norm_window = int(params.get("norm_window") or 60)
        episodes = int(params.get("episodes") or 50)
        episodes = max(10, min(episodes, 500))
        commission = float(params.get("commission") or DEFAULT_COMMISSION)
        stamp_tax = float(params.get("stamp_tax") or DEFAULT_STAMP_TAX)
        initial_cash = float(params.get("initial_cash") or DEFAULT_INITIAL_CASH)

        df = load_stock_ohlcv(stock_code, start_date, end_date)
        logger.info(f"rl dqn train loaded bars={len(df)} job={job_id}")
        _update_job(job_id, progress=2, message=f"已加载 {len(df)} 根日线")
        lookback, norm_window = _clamp_windows(len(df), lookback, norm_window)
        params["lookback"] = lookback
        params["norm_window"] = norm_window
        params["obs_version"] = OBS_VERSION
        params["obs_features"] = list(OBS_FEATURES)
        env = StockTradingEnv(
            df,
            lookback=lookback,
            norm_window=norm_window,
            commission=commission,
            stamp_tax=stamp_tax,
            initial_cash=initial_cash,
        )
        _update_job(job_id, progress=3, message="初始化 DQN Agent")
        agent = DQNAgent(
            state_dim=int(env.observation_space.shape[0]),
            action_dim=int(env.action_space.n),
            gamma=float(params.get("gamma") or 0.99),
            lr=float(params.get("lr") or 1e-3),
            epsilon_start=float(params.get("epsilon_start") or 1.0),
            epsilon_end=float(params.get("epsilon_end") or 0.01),
            epsilon_decay=float(params.get("epsilon_decay") or 0.995),
        )

        model_dir = MODEL_ROOT / job_id
        model_dir.mkdir(parents=True, exist_ok=True)
        best_path = model_dir / "dqn_best.pth"
        final_path = model_dir / "dqn_final.pth"

        episode_rewards: list[float] = []
        episode_navs: list[float] = []
        best_reward = -float("inf")

        # 回写裁剪后的窗口，供回测对齐观测维度
        execute_update(
            "UPDATE trade_rl_job SET params_json=%s WHERE job_id=%s",
            (json.dumps(params, ensure_ascii=False), job_id),
        )
        _update_job(
            job_id,
            progress=5,
            message=f"开始训练 {episodes} episodes",
            metrics={"lookback": lookback, "norm_window": norm_window, "bars": len(df)},
        )
        logger.info(f"rl dqn train loop episodes={episodes} job={job_id}")
        for ep in range(1, episodes + 1):
            obs, _ = env.reset()
            total_reward = 0.0
            while True:
                action = agent.select_action(obs, training=True)
                next_obs, reward, terminated, truncated, _ = env.step(action)
                agent.store_transition(obs, action, reward, next_obs, float(terminated or truncated))
                agent.train_step_once()
                obs = next_obs
                total_reward += float(reward)
                if terminated or truncated:
                    break
            agent.decay_epsilon()
            nav = env.get_nav()
            episode_rewards.append(total_reward)
            episode_navs.append(float(nav))
            if total_reward > best_reward:
                best_reward = total_reward
                agent.save(best_path)

            if ep % max(1, episodes // 20) == 0 or ep == episodes:
                progress = 5 + int(90 * ep / episodes)
                _update_job(
                    job_id,
                    progress=progress,
                    message=f"Episode {ep}/{episodes}",
                    metrics={
                        "episode": ep,
                        "latest_reward": total_reward,
                        "epsilon": agent.epsilon,
                        "best_reward": best_reward,
                    },
                )

        agent.save(final_path)
        model_path = str(best_path if best_path.exists() else final_path)
        metrics = {
            "episodes": episodes,
            "best_reward": float(best_reward),
            "mean_reward_last_20": float(np.mean(episode_rewards[-20:])),
            "final_epsilon": float(agent.epsilon),
            "train_steps": int(agent.train_step),
            "bars": len(df),
            "start": str(df.index[0].date()),
            "end": str(df.index[-1].date()),
        }
        result = {
            "episode_rewards": [float(x) for x in episode_rewards],
            "episode_navs": [float(x) for x in episode_navs],
            "epsilons": [float(x) for x in agent.epsilons],
            "losses_sampled": _downsample([float(x) for x in agent.losses], 300),
        }
        _update_job(
            job_id,
            status="success",
            progress=100,
            message="训练完成",
            metrics=metrics,
            result=result,
            model_path=model_path,
            finished=True,
        )
    except Exception as e:
        logger.exception(f"dqn train failed job={job_id}")
        _update_job(job_id, status="failed", message="训练失败", error_msg=str(e), finished=True)


def start_dqn_train(params: dict[str, Any]) -> dict[str, Any]:
    stock_code = params.get("stock_code") or DEFAULT_STOCK
    job_id = _create_job("dqn_train", stock_code, params)
    threading.Thread(
        target=_run_dqn_train_job,
        args=(job_id, params),
        name=f"rl-dqn-{job_id[:8]}",
        daemon=True,
    ).start()
    return {"job_id": job_id, "status": "pending", "message": "DQN 训练已提交后台"}


def run_dqn_backtest(params: dict[str, Any]) -> dict[str, Any]:
    model_job_id = params.get("model_job_id") or ""
    model_path = params.get("model_path") or ""
    train_params: dict[str, Any] = {}
    if model_job_id:
        job = get_job(model_job_id)
        model_path = model_path or job.get("model_path") or ""
        train_params = job.get("params_json") or {}
        if isinstance(train_params, str):
            try:
                train_params = json.loads(train_params)
            except json.JSONDecodeError:
                train_params = {}
        if not model_path:
            raise ValueError("所选训练任务没有可用模型")
        _require_current_obs(train_params)
    if not model_path or not Path(model_path).exists():
        raise ValueError("模型文件不存在，请先完成 DQN 训练")

    stock_code = params.get("stock_code") or train_params.get("stock_code") or DEFAULT_STOCK
    start_date = params.get("start_date") or "2026-06-01"
    end_date = params.get("end_date") or DEFAULT_END
    # 必须与训练时观测维度一致
    lookback = int(train_params.get("lookback") or params.get("lookback") or 5)
    norm_window = int(train_params.get("norm_window") or params.get("norm_window") or 60)
    commission = float(params.get("commission") or DEFAULT_COMMISSION)
    stamp_tax = float(params.get("stamp_tax") or DEFAULT_STAMP_TAX)
    initial_cash = float(params.get("initial_cash") or DEFAULT_INITIAL_CASH)

    # 回测需要 norm_window 预热，向前多取一段
    warm_start = normalize_date(start_date)
    df_full = load_stock_ohlcv(stock_code, None, end_date)
    # 截到 end；若有 start，保留 start 前 norm_window 根
    end_ts = np.datetime64(normalize_date(end_date))
    df_full = df_full.loc[df_full.index <= end_ts]
    if warm_start:
        start_ts = np.datetime64(warm_start)
        pre = df_full.loc[df_full.index < start_ts]
        post = df_full.loc[df_full.index >= start_ts]
        lookback, norm_window = _clamp_windows(len(pd_concat_frames(pre, post)), lookback, norm_window)
        warm_bars = max(norm_window, MACD_WARMUP)
        if len(pre) > warm_bars:
            pre = pre.iloc[-warm_bars:]
        df = pd_concat_frames(pre, post)
    else:
        df = df_full
        lookback, norm_window = _clamp_windows(len(df), lookback, norm_window)

    if len(df) < max(lookback + 22, MACD_WARMUP + 2):
        raise ValueError("回测区间日线不足，请扩大日期或先采集更多数据")

    env = StockTradingEnv(
        df,
        lookback=lookback,
        norm_window=norm_window,
        commission=commission,
        stamp_tax=stamp_tax,
        initial_cash=initial_cash,
    )
    agent = DQNAgent(
        state_dim=int(env.observation_space.shape[0]),
        action_dim=int(env.action_space.n),
    )
    try:
        agent.load(model_path)
    except Exception as e:
        raise ValueError("模型与当前观测不匹配，请重新训练后再回测") from e
    agent.epsilon = 0.0

    bt = run_timing_backtest(env, agent)
    metrics_dqn = calc_nav_metrics(bt["navs"], initial_cash)
    bh_navs = buy_hold_navs(bt["prices"], initial_cash)
    metrics_bh = calc_nav_metrics(bh_navs, initial_cash)

    buy_idx = [i for i, a in enumerate(bt["actions"]) if a == 1]
    sell_idx = [i for i, a in enumerate(bt["actions"]) if a == 2]

    return {
        "stock_code": stock_code,
        "model_path": model_path,
        "model_job_id": model_job_id,
        "metrics_dqn": metrics_dqn,
        "metrics_bh": metrics_bh,
        "buy_count": len(buy_idx),
        "sell_count": len(sell_idx),
        "curve": {
            "prices": _downsample([float(x) for x in bt["prices"]]),
            "navs": _downsample([float(x) for x in bt["navs"]]),
            "bh_navs": _downsample([float(x) for x in bh_navs]),
            "actions": _downsample([int(x) for x in bt["actions"]]),
            "steps": _downsample([int(x) for x in bt["steps"]]),
        },
    }


def pd_concat_frames(a, b):
    if a is None or len(a) == 0:
        return b
    if b is None or len(b) == 0:
        return a
    return pd.concat([a, b]).sort_index()


def _build_exec_env(params: dict[str, Any]) -> tuple[OrderExecutionEnv, dict]:
    stock_code = params.get("stock_code") or DEFAULT_STOCK
    start_date = params.get("start_date") or DEFAULT_START
    end_date = params.get("end_date") or DEFAULT_END
    total_order = int(params.get("total_order") or 100000)
    num_steps = int(params.get("num_steps") or 48)
    df = load_stock_ohlcv(stock_code, start_date, end_date)
    if len(df) < 5:
        raise ValueError("拆单需要至少 5 个交易日的日线")
    daily_rows = [row for _, row in df.iterrows()]
    adv = float(df["volume"].mean()) or 1.0
    env = OrderExecutionEnv(
        total_order=total_order,
        daily_data_list=daily_rows,
        adv=adv,
        num_steps=num_steps,
        impact_eta=float(params.get("impact_eta") or 0.1),
        impact_gamma=float(params.get("impact_gamma") or 0.05),
    )
    meta = {
        "stock_code": stock_code,
        "bars": len(df),
        "adv": adv,
        "total_order": total_order,
        "num_steps": num_steps,
        "start": str(df.index[0].date()),
        "end": str(df.index[-1].date()),
    }
    return env, meta


def _evaluate_baseline(env: OrderExecutionEnv, strategy_cls, total_order: int, num_steps: int, n: int):
    results = []
    for _ in range(n):
        strategy = strategy_cls(total_order, num_steps)
        obs, _ = env.reset()
        while True:
            action = strategy.get_action(obs)
            obs, _, terminated, truncated, _ = env.step(action)
            if terminated or truncated:
                break
        summary = env.get_execution_summary()
        if summary:
            results.append(summary)
    return results


def _evaluate_ppo(env: OrderExecutionEnv, model, n: int):
    results = []
    for _ in range(n):
        obs, _ = env.reset()
        while True:
            action, _ = model.predict(obs, deterministic=True)
            obs, _, terminated, truncated, _ = env.step(action)
            if terminated or truncated:
                break
        summary = env.get_execution_summary()
        if summary:
            results.append(summary)
    return results


def _capture_exec_trajectory(env: OrderExecutionEnv, policy_fn) -> dict:
    env._day_idx = 42
    obs, _ = env.reset()
    while True:
        action = policy_fn(obs)
        obs, _, terminated, truncated, _ = env.step(action)
        if terminated or truncated:
            break
    h = env.history
    summary = env.get_execution_summary() or {}
    return {
        "steps": list(h["step"]),
        "prices": [float(x) for x in h["price"]],
        "exec_qty": [int(x) for x in h["exec_qty"]],
        "exec_price": [float(x) for x in h["exec_price"]],
        "arrival_price": float(env.arrival_price),
        "summary": summary,
    }


def _run_exec_compare_job(job_id: str, params: dict[str, Any]) -> None:
    try:
        _update_job(job_id, status="running", progress=5, message="构建拆单环境")
        env, meta = _build_exec_env(params)
        total_order = meta["total_order"]
        num_steps = meta["num_steps"]
        eval_n = int(params.get("eval_episodes") or 50)
        eval_n = max(10, min(eval_n, 200))
        timesteps = int(params.get("ppo_timesteps") or 20000)
        timesteps = max(2000, min(timesteps, 100000))
        train_ppo = bool(params.get("train_ppo", True))

        _update_job(job_id, progress=15, message="评估 TWAP/VWAP")
        twap_results = _evaluate_baseline(env, TWAPStrategy, total_order, num_steps, eval_n)
        vwap_results = _evaluate_baseline(env, VWAPStrategy, total_order, num_steps, eval_n)

        ppo_model = None
        ppo_results = []
        model_path = ""
        if train_ppo:
            _update_job(job_id, progress=35, message=f"训练 PPO ({timesteps} steps)")
            from stable_baselines3 import PPO
            from stable_baselines3.common.vec_env import DummyVecEnv

            def _env_fn():
                e, _ = _build_exec_env(params)
                return e

            vec_env = DummyVecEnv([_env_fn])
            ppo_model = PPO(
                "MlpPolicy",
                vec_env,
                learning_rate=3e-4,
                n_steps=min(2048, max(64, timesteps // 10)),
                batch_size=64,
                n_epochs=10,
                gamma=0.99,
                ent_coef=0.01,
                verbose=0,
                policy_kwargs=dict(net_arch=dict(pi=[64, 64], vf=[64, 64])),
            )
            ppo_model.learn(total_timesteps=timesteps)
            model_dir = MODEL_ROOT / job_id
            model_dir.mkdir(parents=True, exist_ok=True)
            model_path = str(model_dir / "ppo_execution.zip")
            ppo_model.save(model_path)
            vec_env.close()

            _update_job(job_id, progress=75, message="评估 PPO")
            ppo_results = _evaluate_ppo(env, ppo_model, eval_n)

        _update_job(job_id, progress=90, message="生成对比轨迹")

        def _run_twap_traj():
            strategy = TWAPStrategy(total_order, num_steps)
            return _capture_exec_trajectory(env, strategy.get_action)

        def _run_vwap_traj():
            strategy = VWAPStrategy(total_order, num_steps)
            return _capture_exec_trajectory(env, strategy.get_action)

        trajectories = {
            "TWAP": _run_twap_traj(),
            "VWAP": _run_vwap_traj(),
        }
        if ppo_model is not None:
            trajectories["PPO"] = _capture_exec_trajectory(
                env, lambda obs: ppo_model.predict(obs, deterministic=True)[0]
            )

        metrics = {
            "meta": meta,
            "twap": summarize_exec_results(twap_results),
            "vwap": summarize_exec_results(vwap_results),
            "ppo": summarize_exec_results(ppo_results) if ppo_results else {"count": 0},
            "eval_episodes": eval_n,
            "ppo_timesteps": timesteps if train_ppo else 0,
        }
        result = {"trajectories": trajectories}
        _update_job(
            job_id,
            status="success",
            progress=100,
            message="拆单对比完成",
            metrics=metrics,
            result=result,
            model_path=model_path,
            finished=True,
        )
    except Exception as e:
        logger.exception(f"exec compare failed job={job_id}")
        _update_job(job_id, status="failed", message="拆单对比失败", error_msg=str(e), finished=True)


def start_exec_compare(params: dict[str, Any]) -> dict[str, Any]:
    stock_code = params.get("stock_code") or DEFAULT_STOCK
    job_id = _create_job("exec_compare", stock_code, params)
    threading.Thread(
        target=_run_exec_compare_job,
        args=(job_id, params),
        name=f"rl-exec-{job_id[:8]}",
        daemon=True,
    ).start()
    return {"job_id": job_id, "status": "pending", "message": "智能拆单对比已提交后台"}
