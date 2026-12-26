# -*- coding: utf-8 -*-
"""拆单基线：TWAP / VWAP。"""
from __future__ import annotations

import numpy as np


class TWAPStrategy:
    def __init__(self, total_order: int, num_steps: int):
        self.qty_per_step = total_order // num_steps
        self.num_steps = num_steps
        self.step = 0

    def get_action(self, obs):
        self.step += 1
        if self.step >= self.num_steps:
            ratio = 1.0
        else:
            remaining = max(float(obs[0]) * 1.0, 1e-8)
            # obs[0] 是剩余量比例；用均匀量相对剩余量的比例
            ratio = float(np.clip((1.0 / self.num_steps) / remaining, 0, 1))
        return np.array([ratio], dtype=np.float32)


class VWAPStrategy:
    def __init__(self, total_order: int, num_steps: int):
        x = np.linspace(0, 1, num_steps)
        weights = 1.5 * (x - 0.5) ** 2 + 0.3
        self.weights = weights / weights.sum()
        self.num_steps = num_steps
        self.step = 0

    def get_action(self, obs):
        remaining_ratio = float(obs[0])
        if self.step < self.num_steps:
            target_ratio = float(self.weights[self.step])
            ratio = target_ratio / remaining_ratio if remaining_ratio > 0 else 0.0
            self.step += 1
        else:
            ratio = 1.0
        return np.array([np.clip(ratio, 0, 1)], dtype=np.float32)
