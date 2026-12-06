<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>智能研报</h2>
        <p>上传财报 → 问答检索 → 国泰君安五步法自动生成深度研报</p>
      </div>
    </div>

    <el-tabs v-model="activeTab">
      <el-tab-pane label="资料与问答" name="docs">
        <el-row :gutter="16">
          <el-col :xs="24" :md="9">
            <div class="panel">
              <div class="panel-title">上传财报</div>
              <el-form :model="uploadForm" label-width="88px" class="upload-form">
                <el-form-item label="股票代码" required>
                  <el-input v-model="uploadForm.stock_code" placeholder="如 600519.SH" clearable />
                </el-form-item>
                <el-form-item label="股票名称">
                  <el-input v-model="uploadForm.stock_name" placeholder="可选" clearable />
                </el-form-item>
                <el-form-item label="报告类型">
                  <el-select v-model="uploadForm.report_type" style="width: 100%">
                    <el-option
                      v-for="t in reportTypes"
                      :key="t.value"
                      :label="t.label"
                      :value="t.value"
                    />
                  </el-select>
                </el-form-item>
                <el-form-item label="报告期">
                  <el-input v-model="uploadForm.report_period" placeholder="如 2025" clearable />
                </el-form-item>
                <el-form-item label="标题">
                  <el-input v-model="uploadForm.title" placeholder="可选，默认用文件名" clearable />
                </el-form-item>
                <el-form-item label="PDF">
                  <el-upload
                    ref="uploadRef"
                    drag
                    :auto-upload="false"
                    :limit="1"
                    accept=".pdf,application/pdf"
                    :on-change="onFileChange"
                    :on-remove="onFileRemove"
                  >
                    <div class="el-upload__text">将 PDF 拖到此处，或<em>点击选择</em></div>
                  </el-upload>
                </el-form-item>
                <el-button type="primary" :loading="uploading" style="width: 100%" @click="doUpload">
                  上传并自动建索
                </el-button>
              </el-form>
            </div>

            <div class="panel" style="margin-top: 12px">
              <div class="panel-title-row">
                <div class="panel-title">文档列表</div>
                <el-button size="small" :loading="listLoading" @click="loadDocs">刷新</el-button>
              </div>
              <el-input
                v-model="filterCode"
                size="small"
                clearable
                placeholder="按股票代码筛选"
                style="margin-bottom: 8px"
                @change="loadDocs"
              />
              <el-table
                :data="docs"
                size="small"
                stripe
                highlight-current-row
                max-height="360"
                @current-change="onSelectDoc"
              >
                <el-table-column prop="stock_code" label="代码" width="100" />
                <el-table-column prop="title" label="标题" min-width="120" show-overflow-tooltip />
                <el-table-column label="状态" width="88">
                  <template #default="{ row }">
                    <el-tag :type="statusType(row.status)" size="small">{{ statusLabel(row.status) }}</el-tag>
                  </template>
                </el-table-column>
                <el-table-column label="" width="64">
                  <template #default="{ row }">
                    <el-button link type="danger" size="small" @click.stop="doDelete(row)">删</el-button>
                  </template>
                </el-table-column>
              </el-table>
            </div>
          </el-col>

          <el-col :xs="24" :md="15">
            <div class="panel chat-panel">
              <div class="panel-title">
                问答
                <span v-if="currentDoc" class="muted">
                  · {{ currentDoc.stock_name || currentDoc.stock_code }} · {{ currentDoc.title }}
                  · {{ statusLabel(currentDoc.status) }}
                </span>
              </div>

              <div ref="chatBoxRef" class="chat-box">
                <div v-if="!messages.length" class="chat-empty muted">
                  请先上传或选择已就绪的财报文档，然后提问。例如：营业收入、净利润、毛利率分别是多少？
                </div>
                <div v-for="(m, idx) in messages" :key="idx" class="msg" :class="m.role">
                  <div class="msg-role">{{ m.role === 'user' ? '我' : '助手' }}</div>
                  <div class="msg-body">
                    <div class="msg-text">{{ m.content }}</div>
                    <div v-if="m.sources?.length" class="sources">
                      <div class="sources-title">来源页码</div>
                      <div v-for="(s, i) in m.sources" :key="i" class="source-item">
                        <el-tag size="small" type="info">第 {{ s.page }} 页</el-tag>
                        <span class="snippet">{{ s.snippet }}</span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              <div class="chat-input">
                <el-input
                  v-model="question"
                  type="textarea"
                  :rows="3"
                  placeholder="针对当前文档提问…"
                  :disabled="!canAsk"
                  @keydown.ctrl.enter="doAsk"
                />
                <div class="chat-actions">
                  <span class="muted">Ctrl + Enter 发送</span>
                  <el-button type="primary" :loading="asking" :disabled="!canAsk" @click="doAsk">
                    发送
                  </el-button>
                </div>
              </div>
            </div>
          </el-col>
        </el-row>
      </el-tab-pane>

      <el-tab-pane label="智能生成" name="generate">
        <el-row :gutter="16">
          <el-col :xs="24" :md="8">
            <div class="panel">
              <div class="panel-title">生成参数</div>
              <el-form label-width="88px">
                <el-form-item label="股票代码" required>
                  <el-input v-model="genForm.stock_code" placeholder="如 600519.SH" clearable />
                </el-form-item>
                <el-form-item label="股票名称">
                  <el-input v-model="genForm.stock_name" placeholder="可选" clearable />
                </el-form-item>
                <el-form-item label="场景">
                  <el-select v-model="genForm.scene" style="width: 100%">
                    <el-option
                      v-for="s in scenes"
                      :key="s.value"
                      :label="s.label"
                      :value="s.value"
                    />
                  </el-select>
                </el-form-item>
                <el-form-item label="限定文档">
                  <el-select
                    v-model="genForm.doc_id"
                    clearable
                    filterable
                    placeholder="默认使用该股票全部就绪文档"
                    style="width: 100%"
                  >
                    <el-option
                      v-for="d in readyDocs"
                      :key="d.id"
                      :label="`${d.stock_code} · ${d.title}`"
                      :value="d.id"
                    />
                  </el-select>
                </el-form-item>
                <el-button
                  type="primary"
                  style="width: 100%"
                  :loading="generating"
                  :disabled="taskRunning"
                  @click="doGenerate"
                >
                  开始生成五步法研报
                </el-button>
              </el-form>
              <p class="hint muted">
                将自动汇总财务/新闻/行情/一致预期，并结合已建索财报做 RAG 检索，串行完成五步分析（耗时较长）。
              </p>
            </div>

            <div v-if="currentTask" class="panel" style="margin-top: 12px">
              <div class="panel-title">任务进度</div>
              <el-descriptions :column="1" size="small" border>
                <el-descriptions-item label="任务ID">{{ currentTask.id }}</el-descriptions-item>
                <el-descriptions-item label="状态">
                  <el-tag :type="taskStatusType(currentTask.status)" size="small">
                    {{ taskStatusLabel(currentTask.status) }}
                  </el-tag>
                </el-descriptions-item>
                <el-descriptions-item label="进度">
                  {{ progressText }}
                </el-descriptions-item>
              </el-descriptions>
              <el-progress
                style="margin-top: 12px"
                :percentage="progressPct"
                :status="progressStatus"
              />
              <div v-if="currentTask.error_msg" class="error-box">{{ currentTask.error_msg }}</div>
            </div>
          </el-col>

          <el-col :xs="24" :md="16">
            <div class="panel">
              <div class="panel-title-row">
                <div class="panel-title">研报预览</div>
                <div>
                  <el-button size="small" :disabled="!reportMd" @click="copyReport">复制</el-button>
                  <el-button size="small" :disabled="!reportMd" @click="downloadReport">下载 MD</el-button>
                </div>
              </div>
              <pre v-if="reportMd" class="report-md">{{ reportMd }}</pre>
              <div v-else class="chat-empty muted">生成完成后在此展示 Markdown 研报。</div>
            </div>
          </el-col>
        </el-row>
      </el-tab-pane>

      <el-tab-pane label="历史研报" name="history">
        <div class="panel">
          <div class="panel-title-row">
            <div class="panel-title">历史任务</div>
            <div class="toolbar">
              <el-input
                v-model="histFilter"
                size="small"
                clearable
                placeholder="按股票代码筛选"
                style="width: 160px; margin-right: 8px"
                @change="loadHistory"
              />
              <el-button size="small" :loading="histLoading" @click="loadHistory">刷新</el-button>
            </div>
          </div>
          <el-table :data="histItems" stripe v-loading="histLoading" @row-click="openHistory">
            <el-table-column prop="id" label="ID" width="70" />
            <el-table-column prop="stock_code" label="代码" width="110" />
            <el-table-column prop="stock_name" label="名称" width="120" />
            <el-table-column prop="scene" label="场景" width="100" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag :type="taskStatusType(row.status)" size="small">
                  {{ taskStatusLabel(row.status) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="data_sources" label="数据源" min-width="160" show-overflow-tooltip />
            <el-table-column prop="created_at" label="创建时间" width="170" />
          </el-table>
        </div>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '@/api'

const activeTab = ref('docs')

const reportTypes = ref([
  { value: 'annual', label: '年报' },
  { value: 'semi', label: '半年报' },
  { value: 'quarter', label: '季报' },
  { value: 'other', label: '其他' },
])
const scenes = ref([
  { value: 'stock_deep', label: '个股深度' },
  { value: 'quarterly', label: '季报速评' },
])

const uploadForm = reactive({
  stock_code: '',
  stock_name: '',
  report_type: 'annual',
  report_period: '',
  title: '',
})
const fileRaw = ref(null)
const uploadRef = ref(null)
const uploading = ref(false)

const filterCode = ref('')
const docs = ref([])
const listLoading = ref(false)
const currentDoc = ref(null)
const pollTimer = ref(null)

const question = ref('')
const asking = ref(false)
const messages = ref([])
const chatBoxRef = ref(null)

const genForm = reactive({
  stock_code: '',
  stock_name: '',
  scene: 'stock_deep',
  doc_id: null,
})
const generating = ref(false)
const currentTask = ref(null)
const taskPollTimer = ref(null)

const histFilter = ref('')
const histItems = ref([])
const histLoading = ref(false)

const canAsk = computed(() => currentDoc.value?.status === 'ready' && !asking.value)
const readyDocs = computed(() => docs.value.filter((d) => d.status === 'ready'))
const reportMd = computed(() => currentTask.value?.report_md || '')
const taskRunning = computed(() =>
  ['pending', 'running'].includes(currentTask.value?.status || ''),
)
const progressPct = computed(() => {
  const p = currentTask.value?.progress_json
  if (!p) return 0
  const step = Number(p.step || 0)
  const total = Number(p.total || 5)
  if (currentTask.value?.status === 'success') return 100
  return Math.min(99, Math.round((step / total) * 100))
})
const progressStatus = computed(() => {
  const st = currentTask.value?.status
  if (st === 'success') return 'success'
  if (st === 'failed') return 'exception'
  return undefined
})
const progressText = computed(() => {
  const p = currentTask.value?.progress_json
  if (!p) return '-'
  return `${p.name || ''} · ${p.message || ''}`
})

watch(
  () => currentDoc.value,
  (doc) => {
    if (!doc) return
    if (!genForm.stock_code) genForm.stock_code = doc.stock_code || ''
    if (!genForm.stock_name) genForm.stock_name = doc.stock_name || ''
  },
)

function statusLabel(s) {
  return (
    {
      uploaded: '已上传',
      indexing: '建索中',
      ready: '就绪',
      failed: '失败',
    }[s] || s
  )
}

function statusType(s) {
  return (
    {
      uploaded: 'info',
      indexing: 'warning',
      ready: 'success',
      failed: 'danger',
    }[s] || 'info'
  )
}

function taskStatusLabel(s) {
  return (
    {
      pending: '排队中',
      running: '生成中',
      success: '已完成',
      failed: '失败',
    }[s] || s
  )
}

function taskStatusType(s) {
  return (
    {
      pending: 'info',
      running: 'warning',
      success: 'success',
      failed: 'danger',
    }[s] || 'info'
  )
}

function onFileChange(file) {
  fileRaw.value = file?.raw || null
}

function onFileRemove() {
  fileRaw.value = null
}

async function doUpload() {
  if (!uploadForm.stock_code.trim()) {
    ElMessage.warning('请填写股票代码')
    return
  }
  if (!fileRaw.value) {
    ElMessage.warning('请选择 PDF 文件')
    return
  }
  uploading.value = true
  try {
    const fd = new FormData()
    fd.append('file', fileRaw.value)
    fd.append('stock_code', uploadForm.stock_code.trim())
    fd.append('stock_name', uploadForm.stock_name.trim())
    fd.append('report_type', uploadForm.report_type)
    fd.append('report_period', uploadForm.report_period.trim())
    fd.append('title', uploadForm.title.trim())
    const doc = await api.ragUpload(fd)
    ElMessage.success('已上传，正在后台建索')
    fileRaw.value = null
    uploadRef.value?.clearFiles?.()
    await loadDocs()
    currentDoc.value = doc
    messages.value = []
    startPollIfNeeded()
  } finally {
    uploading.value = false
  }
}

async function loadDocs() {
  listLoading.value = true
  try {
    const data = await api.ragDocList({
      stock_code: filterCode.value.trim(),
      page: 1,
      size: 50,
    })
    docs.value = data?.items || []
    if (currentDoc.value) {
      const fresh = docs.value.find((d) => d.id === currentDoc.value.id)
      if (fresh) currentDoc.value = fresh
    }
  } finally {
    listLoading.value = false
  }
}

function onSelectDoc(row) {
  if (!row) return
  currentDoc.value = row
  messages.value = []
  startPollIfNeeded()
}

async function doDelete(row) {
  try {
    await ElMessageBox.confirm(`确定删除「${row.title}」？`, '删除文档', { type: 'warning' })
    await api.ragDocDelete({ doc_id: row.id })
    if (currentDoc.value?.id === row.id) {
      currentDoc.value = null
      messages.value = []
    }
    ElMessage.success('已删除')
    await loadDocs()
  } catch {
    /* cancel */
  }
}

function startPollIfNeeded() {
  stopPoll()
  if (!currentDoc.value || !['uploaded', 'indexing'].includes(currentDoc.value.status)) return
  pollTimer.value = setInterval(async () => {
    if (!currentDoc.value) return
    try {
      const detail = await api.ragDocDetail({ doc_id: currentDoc.value.id })
      currentDoc.value = detail
      const idx = docs.value.findIndex((d) => d.id === detail.id)
      if (idx >= 0) docs.value[idx] = detail
      if (detail.status === 'ready') {
        ElMessage.success('建索完成，可以开始提问或生成研报')
        stopPoll()
      } else if (detail.status === 'failed') {
        ElMessage.error(detail.error_msg || '建索失败')
        stopPoll()
      }
    } catch {
      /* ignore */
    }
  }, 2500)
}

function stopPoll() {
  if (pollTimer.value) {
    clearInterval(pollTimer.value)
    pollTimer.value = null
  }
}

async function scrollChat() {
  await nextTick()
  const el = chatBoxRef.value
  if (el) el.scrollTop = el.scrollHeight
}

async function doAsk() {
  const q = question.value.trim()
  if (!q || !canAsk.value) return
  asking.value = true
  messages.value.push({ role: 'user', content: q })
  question.value = ''
  await scrollChat()
  try {
    const data = await api.ragAsk({
      doc_id: currentDoc.value.id,
      question: q,
    })
    messages.value.push({
      role: 'assistant',
      content: data?.answer || '（无回答）',
      sources: data?.sources || [],
    })
  } catch (e) {
    messages.value.push({
      role: 'assistant',
      content: `提问失败：${e?.message || e}`,
      sources: [],
    })
  } finally {
    asking.value = false
    await scrollChat()
  }
}

function stopTaskPoll() {
  if (taskPollTimer.value) {
    clearInterval(taskPollTimer.value)
    taskPollTimer.value = null
  }
}

function startTaskPoll(taskId) {
  stopTaskPoll()
  taskPollTimer.value = setInterval(async () => {
    try {
      const detail = await api.smartReportTask({ task_id: taskId })
      currentTask.value = detail
      if (detail.status === 'success') {
        ElMessage.success('研报生成完成')
        stopTaskPoll()
        loadHistory()
      } else if (detail.status === 'failed') {
        ElMessage.error(detail.error_msg || '生成失败')
        stopTaskPoll()
        loadHistory()
      }
    } catch {
      /* ignore */
    }
  }, 3000)
}

async function doGenerate() {
  if (!genForm.stock_code.trim()) {
    ElMessage.warning('请填写股票代码')
    return
  }
  generating.value = true
  try {
    const task = await api.smartReportGenerate({
      stock_code: genForm.stock_code.trim(),
      stock_name: genForm.stock_name.trim(),
      scene: genForm.scene,
      doc_id: genForm.doc_id || undefined,
    })
    currentTask.value = task
    ElMessage.success('已开始生成，请耐心等待')
    startTaskPoll(task.id)
  } finally {
    generating.value = false
  }
}

async function loadHistory() {
  histLoading.value = true
  try {
    const data = await api.smartReportList({
      stock_code: histFilter.value.trim(),
      page: 1,
      size: 50,
    })
    histItems.value = data?.items || []
  } finally {
    histLoading.value = false
  }
}

async function openHistory(row) {
  if (!row?.id) return
  try {
    const detail = await api.smartReportTask({ task_id: row.id })
    currentTask.value = detail
    activeTab.value = 'generate'
    if (['pending', 'running'].includes(detail.status)) startTaskPoll(detail.id)
  } catch {
    /* handled by interceptor */
  }
}

async function copyReport() {
  if (!reportMd.value) return
  try {
    await navigator.clipboard.writeText(reportMd.value)
    ElMessage.success('已复制到剪贴板')
  } catch {
    ElMessage.error('复制失败')
  }
}

function downloadReport() {
  if (!reportMd.value) return
  const code = currentTask.value?.stock_code || 'report'
  const blob = new Blob([reportMd.value], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${code}_深度研报.md`
  a.click()
  URL.revokeObjectURL(url)
}

onMounted(async () => {
  try {
    const meta = await api.smartReportMeta()
    if (meta?.report_types?.length) reportTypes.value = meta.report_types
    if (meta?.scenes?.length) scenes.value = meta.scenes
  } catch {
    try {
      const ragMeta = await api.ragMeta()
      if (ragMeta?.report_types?.length) reportTypes.value = ragMeta.report_types
    } catch {
      /* keep defaults */
    }
  }
  await loadDocs()
  await loadHistory()
})

onBeforeUnmount(() => {
  stopPoll()
  stopTaskPoll()
})
</script>

<style scoped>
.panel-title {
  font-size: 15px;
  font-weight: 600;
  margin-bottom: 12px;
}
.panel-title-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}
.panel-title-row .panel-title {
  margin-bottom: 0;
}
.upload-form {
  margin-top: 4px;
}
.chat-panel {
  display: flex;
  flex-direction: column;
  min-height: 640px;
}
.chat-box {
  flex: 1;
  min-height: 420px;
  max-height: 560px;
  overflow: auto;
  border: 1px solid var(--mq-border, #e5e7eb);
  border-radius: 10px;
  padding: 12px;
  background: #f8fafc;
}
.chat-empty {
  padding: 40px 12px;
  text-align: center;
  font-size: 13px;
}
.msg {
  display: flex;
  gap: 10px;
  margin-bottom: 14px;
}
.msg-role {
  flex: 0 0 36px;
  height: 28px;
  display: grid;
  place-items: center;
  border-radius: 8px;
  font-size: 12px;
  font-weight: 600;
  background: #e2e8f0;
  color: #334155;
}
.msg.user .msg-role {
  background: #0f766e;
  color: #fff;
}
.msg-body {
  flex: 1;
  min-width: 0;
}
.msg-text {
  white-space: pre-wrap;
  line-height: 1.55;
  font-size: 14px;
  color: #0f172a;
  background: #fff;
  border: 1px solid var(--mq-border, #e5e7eb);
  border-radius: 10px;
  padding: 10px 12px;
}
.sources {
  margin-top: 8px;
  padding: 8px 10px;
  background: #fff;
  border-radius: 8px;
  border: 1px dashed #cbd5e1;
}
.sources-title {
  font-size: 12px;
  font-weight: 600;
  color: #64748b;
  margin-bottom: 6px;
}
.source-item {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  margin-bottom: 6px;
  font-size: 12px;
}
.snippet {
  color: #475569;
  line-height: 1.4;
}
.chat-input {
  margin-top: 12px;
}
.chat-actions {
  margin-top: 8px;
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.muted {
  color: #6b7280;
  font-size: 13px;
  font-weight: 400;
}
.hint {
  margin-top: 12px;
  line-height: 1.5;
}
.report-md {
  margin: 0;
  max-height: 720px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-word;
  font-size: 13px;
  line-height: 1.55;
  background: #f8fafc;
  border: 1px solid var(--mq-border, #e5e7eb);
  border-radius: 10px;
  padding: 14px;
}
.error-box {
  margin-top: 10px;
  color: #b91c1c;
  font-size: 13px;
  line-height: 1.4;
}
.toolbar {
  display: flex;
  align-items: center;
}
</style>
