---
name: strategy-backtest
description: "对指定股票运行策略回测，输出胜率、收益率、最大回撤。"
keywords: 回测, MACD, 双均线, 胜率, 信号
---

# strategy-backtest

## 工具

- `list_strategies`
- `run_backtest(stock_list, strategy_key, start_date, end_date)`
- `get_backtest(backtest_id)`
- `analyze_chan`：用户明确问缠论时使用

默认策略：`macd`、`double_ma`。其他可用策略以 `list_strategies` 为准。

## 流程

1. 确认股票代码和策略
2. 调用 `run_backtest`
3. 解读 total_return、annual_return、max_drawdown、win_rate、trade_count
4. 回测结果不是实盘承诺，必须附风险提示
