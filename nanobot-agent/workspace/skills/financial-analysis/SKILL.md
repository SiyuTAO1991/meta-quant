---
name: financial-analysis
description: "分析财务指标趋势和同行对比。用户要看ROE、毛利率、负债率或财务健康时使用。"
keywords: 财务分析, ROE, 毛利率, 净利率, 负债率, 同行
---

# financial-analysis

## 工具

- `query_finance(ts_code, start_year, end_year)`：多期指标
- `query_finance(ts_code, period="20240930")`：单期
- `compare_finance(ts_codes, year)`：同行对比

## 关注字段

revenue, net_profit, eps, roe, roa, gross_margin, net_margin, debt_ratio, current_ratio, operating_cashflow, total_assets, total_equity

## 流程

1. 拉取目标公司多期财务
2. 看趋势而不是单点
3. 需要对比时再调用 `compare_finance`
4. 给出结论和风险，不要编造库中没有的指标
