# nanobot-agent

Meta Quant 量化助手独立服务，使用 `nanobot-ai==0.4.2`。

```bash
cd nanobot-agent
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m app
```

- 服务地址: http://127.0.0.1:8010
- 健康检查: http://127.0.0.1:8010/agent/health
- 依赖 backend: http://127.0.0.1:8000

环境变量默认读取 `../backend/.env` 中的 `DEEPSEEK_*`。
