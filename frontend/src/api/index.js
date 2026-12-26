import axios from 'axios'
import { ElMessage } from 'element-plus'

const http = axios.create({
  baseURL: '',
  timeout: 60000,
})

http.interceptors.response.use(
  (resp) => {
    const payload = resp.data
    if (payload && typeof payload.code === 'number' && payload.code !== 0) {
      ElMessage.error(payload.message || '请求失败')
      return Promise.reject(payload)
    }
    return payload?.data !== undefined ? payload.data : payload
  },
  (err) => {
    const msg = err?.response?.data?.detail || err.message || '网络错误'
    ElMessage.error(typeof msg === 'string' ? msg : JSON.stringify(msg))
    return Promise.reject(err)
  },
)

export const api = {
  stockDaily: (body) => http.post('/quant/stock/daily', body),
  indexDaily: (body) => http.post('/quant/stock/index/daily', body),
  stockConcept: (body) => http.post('/quant/stock/concept', body),
  stockList: () => http.get('/quant/stock/list'),

  financeIndicator: (body) => http.post('/quant/finance/indicator', body),
  financeIncome: (body) => http.post('/quant/finance/income', body),
  financeBalance: (body) => http.post('/quant/finance/balance', body),
  financeCashflow: (body) => http.post('/quant/finance/cashflow', body),
  financeCompare: (body) => http.post('/quant/finance/compare', body),

  macroList: (body) => http.post('/quant/macro/list', body),
  macroTrend: (body) => http.post('/quant/macro/trend', body),

  newsStock: (body) => http.post('/quant/news/stock', body),
  newsHot: (body) => http.post('/quant/news/hot', body),
  newsDetail: (body) => http.post('/quant/news/detail', body),

  reportList: (body) => http.post('/quant/report/list', body),
  reportDetail: (body) => http.post('/quant/report/detail', body),

  calendarList: (body) => http.post('/quant/calendar/list', body),
  calendarToday: (body) => http.post('/quant/calendar/today', body),

  catalystEvent: (body) => http.post('/quant/catalyst/event', body),
  catalystToday: (body) => http.post('/quant/catalyst/event_today', body),

  crawlTaskList: () => http.post('/quant/crawl/task/list', {}),
  crawlTrigger: (body) => http.post('/quant/crawl/task/trigger', body),
  crawlLog: (body) => http.post('/quant/crawl/task/log', body),
  crawlRetry: (body) => http.post('/quant/crawl/task/retry', body),

  strategyList: (body) => http.post('/quant/strategy/list', body || { page: 1, page_size: 50 }),
  strategyDetail: (body) => http.post('/quant/strategy/detail', body),
  backtestRun: (body) => http.post('/quant/backtest/run', body, { timeout: 180000 }),
  backtestReport: (body) => http.post('/quant/backtest/report', body),
  chanAnalyze: (body) => http.post('/quant/chan/analyze', body, { timeout: 180000 }),

  factorMeta: () => http.post('/quant/factor/meta', {}),
  factorValidateStocks: (body) => http.post('/quant/factor/validate_stocks', body),
  factorEvaluate: (body) => http.post('/quant/factor/evaluate', body, { timeout: 600000 }),
  factorResults: (body) => http.post('/quant/factor/results', body || { page: 1, size: 10 }),

  multiFactorMeta: () => http.post('/quant/multi-factor/meta', {}),
  multiFactorBacktest: (body) => http.post('/quant/multi-factor/backtest', body, { timeout: 600000 }),

  xgboostMeta: () => http.post('/quant/xgboost/meta', {}),
  xgboostPredict: (body) => http.post('/quant/xgboost/predict', body, { timeout: 600000 }),
  lightgbmMeta: () => http.post('/quant/lightgbm/meta', {}),
  lightgbmPredict: (body) => http.post('/quant/lightgbm/predict', body, { timeout: 600000 }),

  ragMeta: () => http.post('/quant/rag/meta', {}),
  ragDocList: (body) => http.post('/quant/rag/docs/list', body || {}),
  ragDocDetail: (body) => http.post('/quant/rag/docs/detail', body),
  ragDocDelete: (body) => http.post('/quant/rag/docs/delete', body),
  ragUpload: (formData) =>
    http.post('/quant/rag/docs/upload', formData, {
      timeout: 600000,
    }),
  ragAsk: (body) => http.post('/quant/rag/ask', body, { timeout: 180000 }),

  smartReportMeta: () => http.post('/quant/smart-report/meta', {}),
  smartReportGenerate: (body) => http.post('/quant/smart-report/generate', body, { timeout: 60000 }),
  smartReportTask: (body) => http.post('/quant/smart-report/task', body, { timeout: 60000 }),
  smartReportList: (body) => http.post('/quant/smart-report/list', body || {}),

  health: () => http.get('/health'),

  rlMeta: () => http.post('/quant/rl/meta', {}),
  rlEnvSmoke: (body) => http.post('/quant/rl/env/smoke', body, { timeout: 180000 }),
  rlDqnTrain: (body) => http.post('/quant/rl/dqn/train', body, { timeout: 60000 }),
  rlDqnBacktest: (body) => http.post('/quant/rl/dqn/backtest', body, { timeout: 300000 }),
  rlExecCompare: (body) => http.post('/quant/rl/execution/compare', body, { timeout: 60000 }),
  rlJobs: (body) => http.post('/quant/rl/jobs', body || {}),
  rlJobDetail: (body) => http.post('/quant/rl/jobs/detail', body),
  rlModels: (body) => http.post('/quant/rl/models', body || {}),

  agentHealth: () => http.get('/agent/health'),
  agentMeta: () => http.post('/agent/meta', {}),
  agentSessionList: () => http.post('/agent/sessions/list', {}),
  agentSessionCreate: () => http.post('/agent/sessions/create', {}),
  agentSessionHistory: (body) => http.post('/agent/sessions/history', body),
  agentSessionDelete: (body) => http.post('/agent/sessions/delete', body),
  agentChatStop: (body) => http.post('/agent/chat/stop', body),
  agentPendingList: (body) => http.post('/agent/pending/list', body),
  agentConfirm: (body) => http.post('/agent/confirm', body),
  agentReports: () => http.post('/agent/reports', {}),
}

export default http
