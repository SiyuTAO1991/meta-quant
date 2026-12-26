# -*- coding: utf-8 -*-
"""日线择时 Gymnasium 环境。"""
from __future__ import annotations

import numpy as np
import gymnasium as gym
from gymnasium import spaces
import pandas as pd

# MACD(12,26,9) 在信号线稳定前不进入观测
MACD_WARMUP = 35
OBS_VERSION = 3
OBS_FEATURES = ("ohlc_z", "volume_z", "macd_hist_z", "position")


def observation_dim(lookback: int) -> int:
    """OHLC、成交量、MACD 柱各 lookback 日，外加当前持仓。"""
    return int(lookback) * 6 + 1


def _macd_hist_pct(close: pd.Series) -> np.ndarray:
    """MACD 柱 / 收盘价。预热期记为 NaN，决策时只用当日及以前的收盘价。"""
    ema_fast = close.ewm(span=12, adjust=False).mean()
    ema_slow = close.ewm(span=26, adjust=False).mean()
    dif = ema_fast - ema_slow
    dea = dif.ewm(span=9, adjust=False).mean()
    hist = dif - dea
    pct = hist / close.replace(0, np.nan)
    values = pct.to_numpy(dtype=float).copy()
    values[:MACD_WARMUP] = np.nan
    return values


class StockTradingEnv(gym.Env):
    """
    状态: lookback 日 OHLC、成交量、MACD 柱相对值的 Z-score，以及当前持仓
    动作: 0=持有 1=买入 2=卖出
    """

    metadata = {"render_modes": ["human"]}

    def __init__(
        self,
        df: pd.DataFrame,
        lookback: int = 5,
        norm_window: int = 252,
        commission: float = 0.00015,
        stamp_tax: float = 0.0005,
        initial_cash: float = 1_000_000,
    ):
        super().__init__()
        self.df = df.reset_index(drop=True)
        if "volume" not in self.df.columns:
            self.df["volume"] = 0.0
        self.df["volume"] = pd.to_numeric(self.df["volume"], errors="coerce").fillna(0.0)
        self.lookback = lookback
        self.norm_window = norm_window
        self.commission = commission
        self.stamp_tax = stamp_tax
        self.initial_cash = float(initial_cash)
        self.macd_hist_pct = _macd_hist_pct(self.df["close"].astype(float))

        self.action_space = spaces.Discrete(3)
        self.observation_space = spaces.Box(
            low=-np.inf, high=np.inf, shape=(observation_dim(lookback),), dtype=np.float32
        )

        self.start_idx = max(lookback, norm_window, MACD_WARMUP)
        self.end_idx = len(self.df) - 2
        if self.end_idx <= self.start_idx:
            raise ValueError(
                f"日线不足：需要至少 {self.start_idx + 2} 根，当前 {len(self.df)}"
            )

        self.current_step = self.start_idx
        self.position = 0
        self.entry_price = 0.0
        self.cash = self.initial_cash
        self.shares = 0
        self.history: dict = {
            "step": [],
            "price": [],
            "action": [],
            "reward": [],
            "position": [],
            "nav": [],
        }

    def _zscore(self, value: float, mu: float, sigma: float) -> float:
        return (float(value) - mu) / sigma

    def _get_obs(self) -> np.ndarray:
        idx = self.current_step
        hist_start = max(0, idx - self.norm_window)
        hist_close = self.df["close"].iloc[hist_start:idx].astype(float)
        mu = float(hist_close.mean())
        sigma = float(hist_close.std())
        if sigma < 1e-8:
            sigma = 1.0

        hist_vol = self.df["volume"].iloc[hist_start:idx].astype(float)
        vol_mu = float(hist_vol.mean()) if len(hist_vol) else 0.0
        vol_sigma = float(hist_vol.std()) if len(hist_vol) else 1.0
        if vol_sigma < 1e-8:
            vol_sigma = 1.0

        # MACD 柱先除以收盘价，再用决策日前的窗口做 Z-score，避免数值过小
        hist_macd = self.macd_hist_pct[hist_start:idx]
        finite_macd = hist_macd[np.isfinite(hist_macd)]
        if len(finite_macd) >= 2:
            macd_mu = float(finite_macd.mean())
            macd_sigma = float(finite_macd.std())
        else:
            macd_mu = 0.0
            macd_sigma = 1.0
        if macd_sigma < 1e-8:
            macd_sigma = 1.0

        obs = []
        volumes = []
        macds = []
        for offset in range(self.lookback, 0, -1):
            row_idx = idx - offset
            row = self.df.iloc[row_idx]
            obs.extend(
                [
                    self._zscore(row["open"], mu, sigma),
                    self._zscore(row["high"], mu, sigma),
                    self._zscore(row["low"], mu, sigma),
                    self._zscore(row["close"], mu, sigma),
                ]
            )
            volumes.append(self._zscore(row["volume"], vol_mu, vol_sigma))
            macd = float(self.macd_hist_pct[row_idx])
            macds.append(0.0 if not np.isfinite(macd) else self._zscore(macd, macd_mu, macd_sigma))
        obs.extend(volumes)
        obs.extend(macds)
        # 决策时已知的持仓：0 空仓，1 持仓。不含当日尚未走完的 K 线。
        obs.append(float(self.position))
        return np.array(obs, dtype=np.float32)

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.current_step = self.start_idx
        self.position = 0
        self.entry_price = 0.0
        self.cash = self.initial_cash
        self.shares = 0
        self.history = {
            "step": [],
            "price": [],
            "action": [],
            "reward": [],
            "position": [],
            "nav": [],
        }
        return self._get_obs(), {}

    def step(self, action):
        current_price = float(self.df["close"].iloc[self.current_step])
        next_price = float(self.df["close"].iloc[self.current_step + 1])
        daily_return = (next_price - current_price) / current_price
        reward = 0.0

        if self.position == 0:
            if action == 1:
                cost = current_price * (1 + self.commission)
                self.shares = int(self.cash / cost / 100) * 100
                if self.shares > 0:
                    self.cash -= self.shares * cost
                    self.entry_price = current_price
                    self.position = 1
                    reward = daily_return - self.commission
            else:
                reward = 0.0
        else:
            if action == 2:
                sell_price = current_price * (1 - self.commission - self.stamp_tax)
                self.cash += self.shares * sell_price
                pnl = (current_price - self.entry_price) / self.entry_price
                reward = pnl - self.commission - self.stamp_tax
                self.shares = 0
                self.position = 0
                self.entry_price = 0.0
            else:
                reward = daily_return

        nav = self.cash + self.shares * current_price
        self.history["step"].append(int(self.current_step))
        self.history["price"].append(current_price)
        self.history["action"].append(int(action))
        self.history["reward"].append(float(reward))
        self.history["position"].append(int(self.position))
        self.history["nav"].append(float(nav))

        self.current_step += 1
        terminated = self.current_step >= self.end_idx
        return self._get_obs(), float(reward), terminated, False, {}

    def get_nav(self) -> float:
        price = float(self.df["close"].iloc[min(self.current_step, len(self.df) - 1)])
        return float(self.cash + self.shares * price)
