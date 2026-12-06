---
name: sentiment-analysis
description: "分析个股新闻、事件催化和宏观风险。"
keywords: 舆情, 新闻, 情绪, 事件, 宏观, 国债
---

# sentiment-analysis

## 工具

- 微观：`query_news`、`query_news_detail`、`query_catalyst`
- 日历：`query_calendar`
- 宏观：`query_macro`，国债用 `CN_BOND_10Y` / `US_BOND_10Y`
- 时效补充：`web_search`

新闻表可能已有 sentiment / sentiment_score，优先使用库内结果再归纳。

VIX、Polymarket 当前库没有，需要时用联网搜索，并标明来源。

## 流程

1. 拉取近期新闻和催化剂
2. 归纳利好/利空/中性
3. 结合宏观利率与通胀
4. 给出观察结论，不直接下单
