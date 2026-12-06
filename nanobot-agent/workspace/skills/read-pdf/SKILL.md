---
name: read-pdf
description: "读取已上传财报并做页码溯源问答。用户要读年报、季报、财报数据时使用。"
keywords: 财报, 年报, PDF, 季报, 页码, 公告
---

# read-pdf

## 工具

- `list_rag_docs(stock_code)`
- `rag_search(question, stock_code, doc_id, top_k)`

## 流程

1. 先列出该股票已上传文档
2. 没有 `ready` 文档时，提示用户到「智能研报」页上传 PDF
3. 有文档则 `rag_search`
4. 回答中引用文档名和页码
5. 检索不到时明确说明，不要编造页码

上传和删除仍由智能研报页面完成。
