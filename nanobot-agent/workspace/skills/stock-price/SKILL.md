---
name: stock-price
description: "查询A股日线行情和走势。用户询问股价、行情、走势、K线时使用。"
keywords: 股价, 行情, 走势, K线, 涨跌, 价格, 成交量
---

# stock-price

## 工具

- `query_kline(ts_code, days=20)`
- `query_index(index_code="000001.SH")`

## 流程

1. 将股票名称映射为 `600519.SH` 这类代码
2. 调用 `query_kline`
3. 用最近一根 K 线的收盘价作为“最新价”，并写明交易日期
4. 分析涨跌、成交量和近期趋势

当前数据源是库内日线，没有分钟线和盘中实时价。
