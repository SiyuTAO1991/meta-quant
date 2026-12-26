# -*- coding: utf-8 -*-
"""智能拆单 Gymnasium 环境。"""
from __future__ import annotations

import numpy as np
import gymnasium as gym
from gymnasium import spaces
import pandas as pd

from app.rl.data import generate_intraday_data


class MarketImpactModel:
    def __init__(self, adv: float, sigma: float, eta: float = 0.1, gamma: float = 0.05, beta: float = 0.5):
        self.adv = max(float(adv), 1.0)
        self.sigma = float(sigma)
        self.eta = eta
        self.gamma = gamma
        self.beta = beta

    def calc_impact(self, volume: float, current_price: float):
        if volume <= 0:
            return 0.0, 0.0, current_price
        participation = volume / self.adv
        temp_impact = self.eta * self.sigma * (participation ** self.beta)
        perm_impact = self.gamma * self.sigma * participation
        impacted_price = current_price * (1 + temp_impact + perm_impact)
        return temp_impact, perm_impact, impacted_price


class OrderExecutionEnv(gym.Env):
    metadata = {"render_modes": ["human"]}

    def __init__(
        self,
        total_order: int,
        daily_data_list: list[pd.Series | dict],
        adv: float,
        num_steps: int = 48,
        impact_eta: float = 0.1,
        impact_gamma: float = 0.05,
    ):
        super().__init__()
        self.total_order = int(total_order)
        self.daily_data_list = list(daily_data_list)
        self.adv = float(adv)
        self.num_steps = int(num_steps)

        self.observation_space = spaces.Box(low=-np.inf, high=np.inf, shape=(5,), dtype=np.float32)
        self.action_space = spaces.Box(
            low=np.array([0.0], dtype=np.float32),
            high=np.array([1.0], dtype=np.float32),
        )

        self.sigma = 0.02
        self.impact_model = MarketImpactModel(adv=self.adv, sigma=self.sigma, eta=impact_eta, gamma=impact_gamma)
        self.current_step = 0
        self.remaining_qty = self.total_order
        self.arrival_price = 0.0
        self.executed_qty = 0
        self.executed_cost = 0.0
        self.intraday = None
        self.history: dict = {
            "step": [],
            "price": [],
            "exec_qty": [],
            "exec_price": [],
            "remaining": [],
            "vwap": [],
        }
        self._day_idx = 0

    def _load_day(self, day_idx: int):
        row = self.daily_data_list[day_idx % len(self.daily_data_list)]
        close = float(row["close"])
        high = float(row["high"])
        low = float(row["low"])
        self.sigma = (high - low) / close if close else 0.02
        self.impact_model.sigma = self.sigma
        self.intraday = generate_intraday_data(row, self.num_steps, seed=day_idx)
        self.arrival_price = float(self.intraday["prices"][0])

    def _get_obs(self) -> np.ndarray:
        remaining_ratio = self.remaining_qty / self.total_order
        time_ratio = (self.num_steps - self.current_step) / self.num_steps
        current_price = float(self.intraday["prices"][self.current_step])
        price_drift = (current_price - self.arrival_price) / self.arrival_price
        if self.executed_qty > 0:
            current_vwap = self.executed_cost / self.executed_qty
            vwap_drift = (current_vwap - self.arrival_price) / self.arrival_price
        else:
            vwap_drift = 0.0
        return np.array(
            [remaining_ratio, time_ratio, price_drift, self.sigma, vwap_drift],
            dtype=np.float32,
        )

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.current_step = 0
        self.remaining_qty = self.total_order
        self.executed_qty = 0
        self.executed_cost = 0.0
        self.history = {
            "step": [],
            "price": [],
            "exec_qty": [],
            "exec_price": [],
            "remaining": [],
            "vwap": [],
        }
        self._load_day(self._day_idx)
        self._day_idx += 1
        return self._get_obs(), {}

    def step(self, action):
        exec_ratio = float(np.clip(action[0], 0, 1))
        if self.current_step == self.num_steps - 1:
            exec_qty = self.remaining_qty
        else:
            exec_qty = int(self.remaining_qty * exec_ratio)
            exec_qty = min(exec_qty, self.remaining_qty)

        market_price = float(self.intraday["prices"][self.current_step + 1])
        if exec_qty > 0:
            _, _, impacted_price = self.impact_model.calc_impact(exec_qty, market_price)
            exec_price = float(impacted_price)
        else:
            exec_price = market_price

        self.executed_cost += exec_qty * exec_price
        self.executed_qty += exec_qty
        self.remaining_qty -= exec_qty

        current_vwap = self.executed_cost / self.executed_qty if self.executed_qty > 0 else 0.0
        self.history["step"].append(int(self.current_step))
        self.history["price"].append(market_price)
        self.history["exec_qty"].append(int(exec_qty))
        self.history["exec_price"].append(float(exec_price if exec_qty > 0 else 0))
        self.history["remaining"].append(int(self.remaining_qty))
        self.history["vwap"].append(float(current_vwap))

        self.current_step += 1
        terminated = self.current_step >= self.num_steps

        reward = 0.0
        if exec_qty > 0:
            impact_cost = (exec_price - market_price) / market_price
            reward -= impact_cost * 50
            uniform_qty = self.total_order / self.num_steps
            if exec_qty > uniform_qty * 2:
                excess = (exec_qty - uniform_qty * 2) / self.total_order
                reward -= excess * 5

        time_left = (self.num_steps - self.current_step) / self.num_steps
        remaining_ratio = self.remaining_qty / self.total_order
        if time_left < 0.2 and remaining_ratio > 0.5:
            reward -= remaining_ratio * 2

        if terminated and self.executed_qty > 0:
            actual_vwap = self.executed_cost / self.executed_qty
            is_cost = (actual_vwap - self.arrival_price) / self.arrival_price
            reward -= abs(is_cost) * 30

        return self._get_obs(), float(reward), terminated, False, {
            "exec_qty": exec_qty,
            "exec_price": exec_price,
        }

    def get_execution_summary(self) -> dict | None:
        if self.executed_qty <= 0:
            return None
        actual_vwap = self.executed_cost / self.executed_qty
        is_cost = (actual_vwap - self.arrival_price) / self.arrival_price
        market_vwap = float(self.intraday["vwap"])
        vwap_slip = (actual_vwap - market_vwap) / market_vwap
        return {
            "arrival_price": float(self.arrival_price),
            "actual_vwap": float(actual_vwap),
            "market_vwap": market_vwap,
            "implementation_shortfall": float(is_cost),
            "vwap_slippage": float(vwap_slip),
            "total_executed": int(self.executed_qty),
            "num_slices": int(sum(1 for q in self.history["exec_qty"] if q > 0)),
        }
