---
name: web-search
description: "联网搜索最新政策、评级、公告和时效信息。"
keywords: 联网, 搜索, 最新, 政策, 评级
---

# web-search

库内已有的行情、财务、新闻优先用对应工具。以下情况再用内置 `web_search` / `web_fetch`：

- 最新政策、行业动态
- 券商最新评级和目标价
- 库内没有的宏观风险信息

多轮搜索：第一轮找事实，第二轮补缺口，第三轮核对来源。每轮后调用 `think_tool`。
