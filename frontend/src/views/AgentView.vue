<template>
  <div class="agent-page">
    <div class="page-header">
      <div>
        <h2>量化助手</h2>
        <p>Charles 投研助手 · 行情 / 财务 / 财报 / 回测 / 五步法研报</p>
      </div>
      <div class="toolbar">
        <el-tag v-if="meta.model" size="small" effect="plain">{{ meta.model }}</el-tag>
        <el-button @click="newSession">新会话</el-button>
      </div>
    </div>

    <div class="agent-layout">
      <aside class="panel session-pane">
        <div class="panel-title-row">
          <div class="panel-title">会话</div>
          <div class="session-actions">
            <el-button size="small" text @click="loadSessions">刷新</el-button>
            <el-button size="small" type="primary" @click="newSession">新增</el-button>
          </div>
        </div>
        <div v-if="!sessions.length" class="muted empty">还没有会话</div>
        <div class="session-list">
          <div
            v-for="item in sessions"
            :key="item.key"
            class="session-item"
            :class="{ active: item.key === sessionKey }"
            @click="openSession(item.key)"
          >
            <div class="session-main">
              <div class="session-title">{{ item.title || item.preview || '新会话' }}</div>
              <div class="session-preview">{{ item.preview || '暂无内容' }}</div>
            </div>
            <el-button
              class="session-delete"
              size="small"
              text
              type="danger"
              @click.stop="removeSession(item)"
            >
              删除
            </el-button>
          </div>
        </div>
      </aside>

      <section class="panel chat-pane">
        <div class="quick-row">
          <el-button v-for="q in quicks" :key="q" size="small" @click="useQuick(q)">{{ q }}</el-button>
        </div>
        <div ref="msgBox" class="msg-list">
          <div v-if="!messages.length" class="muted empty">向 Charles 提问，例如：茅台最近 20 日走势怎么样</div>
          <div v-for="(m, idx) in messages" :key="idx" class="msg" :class="m.role">
            <div class="msg-role">{{ m.role === 'user' ? '我' : 'Charles' }}</div>
            <div class="msg-body" v-html="renderMd(m.content)"></div>
          </div>
        </div>
        <div class="composer">
          <el-input
            v-model="draft"
            type="textarea"
            :rows="3"
            placeholder="输入问题，Enter 发送，Shift+Enter 换行"
            @keydown.enter.exact.prevent="send"
          />
          <div class="composer-actions">
            <el-button :disabled="!running" @click="stop">停止</el-button>
            <el-button type="primary" :loading="running" @click="send">发送</el-button>
          </div>
        </div>
      </section>

      <aside class="side-pane">
        <section class="panel side-box traces-box">
          <div class="panel-title">工具轨迹</div>
          <div ref="traceBox" class="side-box-body">
            <div v-if="!traces.length" class="muted empty">本轮还没有调用工具</div>
            <div v-for="(t, idx) in traces" :key="idx" class="trace-item">
              <el-tag size="small" :type="t.status === 'failed' ? 'danger' : t.status === 'running' ? 'warning' : 'success'">
                {{ t.status }}
              </el-tag>
              <span>{{ t.name }}</span>
            </div>
          </div>
        </section>

        <section class="panel side-box pending-box">
          <div class="panel-title">待确认</div>
          <div class="side-box-body">
            <div v-if="!pending.length" class="muted empty">没有待确认操作</div>
            <div v-for="p in pending" :key="p.action_id" class="pending-item">
              <div>{{ p.summary }}</div>
              <div class="pending-actions">
                <el-button size="small" type="primary" @click="confirmAction(p, true)">确认执行</el-button>
                <el-button size="small" @click="confirmAction(p, false)">取消</el-button>
              </div>
            </div>
          </div>
        </section>

        <section class="panel side-box reports-box">
          <div class="panel-title">已保存研报</div>
          <div class="side-box-body">
            <div v-if="!reports.length" class="muted empty">暂无</div>
            <div v-for="r in reports" :key="r.name" class="report-item">{{ r.name }}</div>
          </div>
        </section>
      </aside>
    </div>
  </div>
</template>

<script setup>
import { nextTick, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '@/api'

const meta = reactive({ model: '', backend_ok: false })
const sessions = ref([])
const sessionKey = ref('')
const messages = ref([])
const traces = ref([])
const pending = ref([])
const reports = ref([])
const draft = ref('')
const running = ref(false)
const msgBox = ref(null)
const traceBox = ref(null)
let abortCtrl = null

const quicks = [
  '茅台最近20日走势怎么样',
  '看一下600519最近几个报告期的营收和ROE',
  '根据已上传财报说明茅台经营情况并给出页码',
  '用MACD回测600519',
  'quantdb里2024-09-30财务数据有多少只股票',
  '帮我写一份贵州茅台五步法研报',
]

function escapeHtml(text) {
  return String(text || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
}

function renderMd(text) {
  let html = escapeHtml(text)
  html = html.replace(/```([\s\S]*?)```/g, '<pre>$1</pre>')
  html = html.replace(/^### (.*)$/gm, '<h4>$1</h4>')
  html = html.replace(/^## (.*)$/gm, '<h3>$1</h3>')
  html = html.replace(/^# (.*)$/gm, '<h2>$1</h2>')
  html = html.replace(/(?:^\|.+\|\s*$\n?)+/gm, (block) => {
    const rows = block
      .trim()
      .split('\n')
      .filter((line) => !/^\|\s*:?-+:?\s*(\|\s*:?-+:?\s*)+\|$/.test(line.trim()))
      .map((line) =>
        line
          .trim()
          .replace(/^\||\|$/g, '')
          .split('|')
          .map((cell) => `<td>${cell.trim()}</td>`)
          .join(''),
      )
      .map((cells) => `<tr>${cells}</tr>`)
      .join('')
    return `<table>${rows}</table>`
  })
  html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>')
  html = html.replace(/\n/g, '<br/>')
  return html
}

async function scrollBottom() {
  await nextTick()
  if (msgBox.value) msgBox.value.scrollTop = msgBox.value.scrollHeight
}

async function scrollTraces() {
  await nextTick()
  if (traceBox.value) traceBox.value.scrollTop = traceBox.value.scrollHeight
}

async function loadMeta() {
  try {
    const data = await api.agentMeta()
    Object.assign(meta, data || {})
  } catch {
    /* interceptor already提示 */
  }
}

async function loadSessions() {
  sessions.value = (await api.agentSessionList()) || []
}

async function loadReports() {
  const data = await api.agentReports()
  reports.value = data?.items || []
}

async function newSession() {
  if (running.value) await stop()
  const data = await api.agentSessionCreate()
  sessionKey.value = data.session_key
  messages.value = []
  traces.value = []
  pending.value = []
  await loadSessions()
}

async function removeSession(item) {
  const key = item?.key
  if (!key) return
  try {
    await ElMessageBox.confirm(`确定删除会话「${item.title || item.preview || '新会话'}」？`, '删除会话', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  if (running.value && sessionKey.value === key) await stop()
  await api.agentSessionDelete({ session_key: key })
  ElMessage.success('会话已删除')
  await loadSessions()
  if (sessionKey.value !== key) return
  if (sessions.value.length) await openSession(sessions.value[0].key)
  else await newSession()
}

async function openSession(key) {
  sessionKey.value = key
  const data = await api.agentSessionHistory({ session_key: key })
  const rows = data?.messages || []
  messages.value = rows
    .filter((m) => m.role === 'user' || m.role === 'assistant')
    .map((m) => ({ role: m.role, content: typeof m.content === 'string' ? m.content : JSON.stringify(m.content) }))
    .filter((m) => String(m.content || '').trim())
  traces.value = []
  await loadPending()
  await scrollBottom()
}

async function loadPending() {
  if (!sessionKey.value) {
    pending.value = []
    return
  }
  pending.value = (await api.agentPendingList({ session_key: sessionKey.value })) || []
}

function useQuick(text) {
  draft.value = text
}

async function send() {
  const text = draft.value.trim()
  if (!text || running.value) return
  if (!sessionKey.value) await newSession()
  messages.value.push({ role: 'user', content: text })
  const assistant = { role: 'assistant', content: '' }
  messages.value.push(assistant)
  draft.value = ''
  traces.value = []
  running.value = true
  abortCtrl = new AbortController()
  await scrollBottom()
  try {
    const resp = await fetch('/agent/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text, session_key: sessionKey.value }),
      signal: abortCtrl.signal,
    })
    if (!resp.ok || !resp.body) throw new Error('助手流式接口失败')
    const reader = resp.body.getReader()
    const decoder = new TextDecoder()
    let buf = ''
    while (true) {
      const { value, done } = await reader.read()
      if (done) break
      buf += decoder.decode(value, { stream: true })
      const parts = buf.split('\n\n')
      buf = parts.pop() || ''
      for (const part of parts) {
        const line = part.split('\n').find((l) => l.startsWith('data:'))
        if (!line) continue
        const event = JSON.parse(line.slice(5).trim())
        handleEvent(event, assistant)
      }
      await scrollBottom()
    }
  } catch (err) {
    if (err?.name !== 'AbortError') {
      assistant.content += `\n\n（生成中断：${err.message || err}）`
      ElMessage.error(err.message || '对话失败')
    }
  } finally {
    running.value = false
    abortCtrl = null
    await loadSessions()
    await loadPending()
    await loadReports()
    await scrollBottom()
  }
}

function handleEvent(event, assistant) {
  if (event.type === 'session' && event.session_key) {
    sessionKey.value = event.session_key
  } else if (event.type === 'text.delta') {
    assistant.content += event.delta || ''
  } else if (event.type === 'tool.started') {
    traces.value.push({ name: event.name, status: 'running' })
    scrollTraces()
  } else if (event.type === 'tool.completed') {
    const last = [...traces.value].reverse().find((t) => t.name === event.name && t.status === 'running')
    if (last) last.status = 'done'
    else traces.value.push({ name: event.name, status: 'done' })
    scrollTraces()
  } else if (event.type === 'tool.failed') {
    traces.value.push({ name: event.name, status: 'failed' })
    scrollTraces()
  } else if (event.type === 'run.completed' && event.result?.content && !assistant.content) {
    assistant.content = event.result.content
  } else if (event.type === 'run.failed') {
    assistant.content += `\n\n（失败：${event.error || '未知错误'}）`
  } else if (event.type === 'pending') {
    pending.value = event.items || []
  }
}

async function stop() {
  abortCtrl?.abort()
  if (sessionKey.value) {
    try {
      await api.agentChatStop({ session_key: sessionKey.value })
    } catch {
      /* ignore */
    }
  }
  running.value = false
}

async function confirmAction(item, approved) {
  const data = await api.agentConfirm({ action_id: item.action_id, approved })
  await loadPending()
  const summary = approved
    ? `用户已确认执行 ${item.action}，结果：${JSON.stringify(data.result || data)}`
    : `用户取消了 ${item.action}`
  draft.value = summary
  await send()
}

onMounted(async () => {
  await loadMeta()
  await loadSessions()
  await loadReports()
  if (sessions.value.length) await openSession(sessions.value[0].key)
  else await newSession()
})
</script>

<style scoped>
.agent-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: calc(100vh - 110px);
}

.agent-layout {
  display: grid;
  grid-template-columns: 240px 1fr 280px;
  gap: 12px;
  min-height: 0;
  flex: 1;
}

.session-pane,
.chat-pane,
.side-pane {
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.side-pane {
  gap: 12px;
}

.panel-title {
  font-weight: 650;
  margin-bottom: 8px;
}

.panel-title-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.session-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}

.session-list {
  overflow: auto;
  min-height: 0;
  flex: 1;
}

.session-item {
  width: 100%;
  text-align: left;
  border: 1px solid var(--mq-border);
  background: #fff;
  border-radius: 8px;
  padding: 8px;
  margin-bottom: 8px;
  cursor: pointer;
  display: flex;
  align-items: flex-start;
  gap: 6px;
}

.session-main {
  flex: 1;
  min-width: 0;
}

.session-delete {
  flex: none;
  padding: 0 4px;
}

.session-item.active {
  border-color: #14b8a6;
  background: #f0fdfa;
}

.session-title {
  font-size: 13px;
  font-weight: 600;
}

.session-preview,
.empty {
  font-size: 12px;
}

.quick-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}

.msg-list {
  flex: 1;
  overflow: auto;
  padding-right: 4px;
}

.msg {
  margin-bottom: 12px;
}

.msg.user .msg-body {
  background: #ecfeff;
}

.msg.assistant .msg-body {
  background: #f8fafc;
}

.msg-role {
  font-size: 12px;
  color: var(--mq-muted);
  margin-bottom: 4px;
}

.msg-body {
  border: 1px solid var(--mq-border);
  border-radius: 10px;
  padding: 10px 12px;
  line-height: 1.6;
  font-size: 14px;
}

.msg-body :deep(pre) {
  white-space: pre-wrap;
  background: #0f172a;
  color: #e2e8f0;
  padding: 8px;
  border-radius: 8px;
}

.msg-body :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 8px 0;
  font-size: 13px;
}

.msg-body :deep(td) {
  border: 1px solid var(--mq-border);
  padding: 4px 8px;
}

.composer {
  margin-top: 10px;
}

.composer-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 8px;
}

.side-box {
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.traces-box {
  flex: 1.5;
}

.pending-box,
.reports-box {
  flex: 0.75;
}

.side-box-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding-right: 4px;
}

.trace-item,
.pending-item,
.report-item {
  font-size: 13px;
  margin-bottom: 8px;
}

.trace-item {
  display: flex;
  gap: 8px;
  align-items: center;
}

.pending-actions {
  display: flex;
  gap: 6px;
  margin-top: 6px;
}

@media (max-width: 1100px) {
  .agent-layout {
    grid-template-columns: 1fr;
  }
  .agent-page {
    height: auto;
  }
  .traces-box,
  .pending-box,
  .reports-box {
    flex: none;
  }
  .traces-box .side-box-body {
    max-height: 280px;
  }
  .pending-box .side-box-body,
  .reports-box .side-box-body {
    max-height: 160px;
  }
}
</style>
