---
name: compare-reports
description: "跨期或跨公司对比财务与财报观点。"
keywords: 对比, 同比, 环比, 同行, 跨期
---

# compare-reports

## 工具

- 跨期：`query_finance` 拉多期，必要时 `rag_search` 不同报告期文档
- 跨公司：`compare_finance` + 各公司 `rag_search`

## 流程

1. 明确对比维度：营收、净利、毛利率、ROE、经营现金流
2. 先用财务接口拿到可核对数字
3. 再用财报检索补充管理层表述
4. 输出对比表和结论
