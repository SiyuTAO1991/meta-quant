# -*- coding: utf-8 -*-
"""择时回测与拆单评估。"""
from __future__ import annotations

from typing import Any

import numpy as np


def run_timing_backtest(env, agent) -> dict[str, Any]:
    obs, _ = env.reset()
    total_reward = 0.0
    daily_navs = []
    daily_actions = []
    while True:
        action = agent.select_action(obs, training=False)
        next_obs, reward, terminated, truncated, _ = env.step(action)
        daily_navs.append(env.get_nav())
        daily_actions.append(int(action))
        total_reward += float(reward)
        obs = next_obs
        if terminated or truncated:
            break
    h = env.history
    return {
        "navs": daily_navs,
        "actions": daily_actions,
        "prices": list(h["price"]),
        "steps": list(h["step"]),
        "positions": list(h["position"]),
        "total_reward": total_reward,
    }


def calc_nav_metrics(navs: list[float], initial_cash: float) -> dict[str, float]:
    navs_arr = np.array(navs, dtype=float)
    if len(navs_arr) < 2:
        return {
            "total_return": 0.0,
            "annual_return": 0.0,
            "annual_vol": 0.0,
            "sharpe": 0.0,
            "max_drawdown": 0.0,
            "calmar": 0.0,
            "daily_win_rate": 0.0,
            "profit_loss_ratio": 0.0,
            "trading_days": float(len(navs_arr)),
            "final_nav": float(navs_arr[-1]) if len(navs_arr) else initial_cash,
        }

    returns = np.diff(navs_arr) / navs_arr[:-1]
    total_return = (navs_arr[-1] - initial_cash) / initial_cash
    trading_days = len(navs_arr)
    years = trading_days / 252
    if years > 0 and total_return > -1:
        annual_return = (1 + total_return) ** (1 / years) - 1
    else:
        annual_return = total_return

    if len(returns) > 1 and np.std(returns) > 0:
        sharpe = (np.mean(returns) - 0.02 / 252) / np.std(returns) * np.sqrt(252)
    else:
        sharpe = 0.0

    peak = np.maximum.accumulate(navs_arr)
    drawdown = (peak - navs_arr) / peak
    max_drawdown = float(np.max(drawdown))
    calmar = float(annual_return / max_drawdown) if max_drawdown > 0 else 0.0
    win_days = int(np.sum(returns > 0))
    daily_win_rate = win_days / len(returns) if len(returns) else 0.0
    avg_win = float(np.mean(returns[returns > 0])) if np.any(returns > 0) else 0.0
    avg_loss = float(np.mean(returns[returns < 0])) if np.any(returns < 0) else 0.0
    profit_loss_ratio = abs(avg_win / avg_loss) if avg_loss != 0 else 0.0
    annual_vol = float(np.std(returns) * np.sqrt(252))

    return {
        "total_return": float(total_return),
        "annual_return": float(annual_return),
        "annual_vol": annual_vol,
        "sharpe": float(sharpe),
        "max_drawdown": max_drawdown,
        "calmar": calmar,
        "daily_win_rate": float(daily_win_rate),
        "profit_loss_ratio": float(profit_loss_ratio),
        "trading_days": float(trading_days),
        "final_nav": float(navs_arr[-1]),
    }


def buy_hold_navs(prices: list[float], initial_cash: float) -> list[float]:
    if not prices:
        return []
    shares = initial_cash / prices[0]
    return [shares * p for p in prices]


def summarize_exec_results(results: list[dict]) -> dict[str, Any]:
    if not results:
        return {"count": 0}
    is_list = [r["implementation_shortfall"] * 10000 for r in results]
    slip_list = [r["vwap_slippage"] * 10000 for r in results]
    return {
        "count": len(results),
        "is_bps_mean": float(np.mean(is_list)),
        "is_bps_std": float(np.std(is_list)),
        "is_bps_median": float(np.median(is_list)),
        "is_bps_list": [float(x) for x in is_list],
        "vwap_slip_bps_mean": float(np.mean(slip_list)),
        "vwap_slip_bps_std": float(np.std(slip_list)),
        "vwap_slip_bps_list": [float(x) for x in slip_list],
    }
