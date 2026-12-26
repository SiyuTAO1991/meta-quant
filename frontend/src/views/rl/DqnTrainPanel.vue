<template>
  <div class="panel">
    <el-form :model="form" label-width="100px" class="cfg">
      <el-row :gutter="16">
        <el-col :xs="24" :md="6">
          <el-form-item label="训练开始日">
            <el-date-picker
              :model-value="trainStartDate"
              type="date"
              value-format="YYYY-MM-DD"
              disabled
              style="width: 100%"
            />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="6">
          <el-form-item label="训练结束日">
            <el-date-picker v-model="form.train_end" type="date" value-format="YYYY-MM-DD" style="width: 100%" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="6">
          <el-form-item label="Episodes">
            <el-input-number v-model="form.episodes" :min="10" :max="500" :step="10" style="width: 100%" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="6">
          <el-form-item label="学习率">
            <el-input-number v-model="form.lr" :min="0.0001" :max="0.1" :step="0.0005" :precision="4" style="width: 100%" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="6">
          <el-form-item label="Gamma">
            <el-input-number v-model="form.gamma" :min="0.5" :max="1" :step="0.01" :precision="2" style="width: 100%" />
          </el-form-item>
        </el-col>
      </el-row>
      <el-form-item>
        <el-button type="primary" :loading="submitting" @click="startTrain">提交训练</el-button>
        <el-button :disabled="!jobId" @click="refreshJob">刷新进度</el-button>
        <span v-if="jobId" class="muted">job: {{ jobId }}</span>
      </el-form-item>
    </el-form>

    <div v-if="job" class="status-row">
      <el-tag :type="statusType(job.status)">{{ job.status }}</el-tag>
      <el-progress :percentage="job.progress || 0" style="flex: 1; margin: 0 12px" />
      <span class="muted">{{ job.message }}</span>
    </div>
    <el-alert v-if="job?.error_msg" type="error" :title="job.error_msg" show-icon :closable="false" class="mb" />

    <el-descriptions v-if="job?.metrics_json" :column="4" border size="small" class="mb">
      <el-descriptions-item label="最佳奖励">{{ fmt(job.metrics_json.best_reward) }}</el-descriptions-item>
      <el-descriptions-item label="近20轮均值">{{ fmt(job.metrics_json.mean_reward_last_20) }}</el-descriptions-item>
      <el-descriptions-item label="Epsilon">{{ fmt(job.metrics_json.final_epsilon || job.metrics_json.epsilon) }}</el-descriptions-item>
      <el-descriptions-item label="训练步数">{{ job.metrics_json.train_steps || '-' }}</el-descriptions-item>
    </el-descriptions>

    <div v-if="rewardOption" class="chart-box">
      <v-chart class="chart" :option="rewardOption" autoresize />
    </div>
    <div v-if="epsOption" class="chart-box short">
      <v-chart class="chart" :option="epsOption" autoresize />
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import VChart from 'vue-echarts'
import { api } from '@/api'

use([CanvasRenderer, LineChart, GridComponent, TooltipComponent, LegendComponent])

const props = defineProps({
  shared: { type: Object, required: true },
})
const emit = defineEmits(['trained'])

const submitting = ref(false)
const jobId = ref('')
const job = ref(null)
let timer = null

const form = reactive({
  train_end: '2026-12-31',
  episodes: 50,
  lr: 0.001,
  gamma: 0.99,
})

const trainStartDate = computed(() => (props.shared.range || [])[0] || '')

function fmt(v) {
  return v == null || v === '' ? '-' : Number(v).toFixed(4)
}
function statusType(s) {
  if (s === 'success') return 'success'
  if (s === 'failed') return 'danger'
  if (s === 'running') return 'warning'
  return 'info'
}

async function startTrain() {
  submitting.value = true
  try {
    const [start_date] = props.shared.range || []
    const data = await api.rlDqnTrain({
      stock_code: props.shared.stock_code,
      start_date,
      end_date: form.train_end,
      lookback: props.shared.lookback || 5,
      norm_window: props.shared.norm_window || 252,
      episodes: form.episodes,
      commission: props.shared.commission,
      stamp_tax: props.shared.stamp_tax,
      initial_cash: props.shared.initial_cash,
      lr: form.lr,
      gamma: form.gamma,
    })
    jobId.value = data.job_id
    ElMessage.success(data.message || '已提交训练')
    startPoll()
  } catch {
    /* interceptor */
  } finally {
    submitting.value = false
  }
}

async function refreshJob() {
  if (!jobId.value) return
  job.value = await api.rlJobDetail({ job_id: jobId.value })
  if (job.value.status === 'success') {
    stopPoll()
    emit('trained')
    ElMessage.success('训练完成')
  } else if (job.value.status === 'failed') {
    stopPoll()
  }
}

function startPoll() {
  stopPoll()
  refreshJob()
  timer = setInterval(refreshJob, 2500)
}
function stopPoll() {
  if (timer) {
    clearInterval(timer)
    timer = null
  }
}
onBeforeUnmount(stopPoll)

const rewardOption = computed(() => {
  const rewards = job.value?.result_json?.episode_rewards
  if (!rewards?.length) return null
  const window = Math.min(20, Math.max(1, Math.floor(rewards.length / 5)))
  const ma = []
  for (let i = 0; i < rewards.length; i++) {
    if (i + 1 < window) {
      ma.push(null)
      continue
    }
    const slice = rewards.slice(i + 1 - window, i + 1)
    ma.push(slice.reduce((a, b) => a + b, 0) / slice.length)
  }
  return {
    title: { text: '训练奖励曲线', left: 0, textStyle: { fontSize: 14 } },
    tooltip: { trigger: 'axis' },
    legend: { data: ['每轮奖励', `${window}轮均值`] },
    grid: { left: 48, right: 24, top: 48, bottom: 32 },
    xAxis: { type: 'category', data: rewards.map((_, i) => i + 1) },
    yAxis: { type: 'value', scale: true },
    series: [
      { name: '每轮奖励', type: 'line', data: rewards, showSymbol: false, lineStyle: { width: 1, opacity: 0.4 } },
      { name: `${window}轮均值`, type: 'line', data: ma, showSymbol: false, lineStyle: { width: 2 } },
    ],
  }
})

const epsOption = computed(() => {
  const eps = job.value?.result_json?.epsilons
  if (!eps?.length) return null
  return {
    title: { text: 'Epsilon 衰减', left: 0, textStyle: { fontSize: 14 } },
    tooltip: { trigger: 'axis' },
    grid: { left: 48, right: 24, top: 48, bottom: 32 },
    xAxis: { type: 'category', data: eps.map((_, i) => i + 1) },
    yAxis: { type: 'value' },
    series: [{ type: 'line', data: eps, showSymbol: false }],
  }
})
</script>

<style scoped>
.panel {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 16px;
}
.status-row {
  display: flex;
  align-items: center;
  margin: 8px 0 16px;
}
.muted {
  color: #64748b;
  font-size: 12px;
  margin-left: 8px;
}
.mb {
  margin-bottom: 12px;
}
.chart-box {
  height: 300px;
  margin-bottom: 12px;
}
.chart-box.short {
  height: 220px;
}
.chart {
  width: 100%;
  height: 100%;
}
</style>
