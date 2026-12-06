---
name: investment-research
description: "投研分析技能索引。不确定用哪个技能时先读本文件。"
---

# 投研分析技能索引

| 用户需求 | 主要技能 | 辅助技能 |
|---------|---------|---------|
| 写研报/深度分析/五步法 | write-report | web-search, read-pdf, financial-analysis |
| 查行情/走势/K线 | stock-price | - |
| 搜最新新闻/政策/评级 | web-search | - |
| 读财报/查报告数据 | read-pdf | - |
| 分析财务指标/ROE/负债率 | financial-analysis | read-pdf |
| 跨期对比/同行对比 | compare-reports | financial-analysis, read-pdf |
| 舆情/事件/宏观风险 | sentiment-analysis | web-search |
| 策略回测/买卖信号 | strategy-backtest | stock-price |
| 库内统计/表结构 | schema-exploration | query-writing |
| 多轮深度研究 | deep-research | web-search |

## 规则

1. 写研报优先 `write-report`
2. 库内数据优先走量化工具，时效信息再用 `web_search`
3. 所有原训练营脚本改为调用工具，禁止 exec
4. 多轮搜索是核心：发现新线索后追加检索
