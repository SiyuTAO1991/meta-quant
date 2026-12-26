<template>
  <div class="panel">
    <el-form :model="form" label-width="110px">
      <el-row :gutter="16">
        <el-col :xs="24" :md="6">
          <el-form-item label="目标股数">
            <el-input-number v-model="form.total_order" :min="1000" :step="10000" style="width: 100%" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="6">
          <el-form-item label="时段数">
            <el-input-number v-model="form.num_steps" :min="8" :max="96" style="width: 100%" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="6">
          <el-form-item label="评估次数">
            <el-input-number v-model="form.eval_episodes" :min="10" :max="200" style="width: 100%" />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="6">
          <el-form-item label="PPO步数">
            <el-input-number v-model="form.ppo_timesteps" :min="2000" :max="100000" :step="1000" style="width: 100%" />
          </el-form-item>
        </el-col>
      </el-row>
      <el-form-item label="训练 PPO">
        <el-switch v-model="form.train_ppo" />
        <span class="muted">关闭则只跑 TWAP/VWAP 基线</span>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" :loading="submitting" @click="startCompare">开始对比</el-button>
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

    <el-table v-if="summaryRows.length" :data="summaryRows" size="small" border class="mb">
      <el-table-column prop="name" label="策略" width="100" />
      <el-table-column prop="count" label="样本数" width="90" />
      <el-table-column prop="is_mean" label="执行缺口均值(bps)" />
      <el-table-column prop="is_std" label="执行缺口标准差" />
      <el-table-column prop="slip_mean" label="VWAP滑点均值(bps)" />
    </el-table>

    <div v-if="boxOption" class="chart-box">
      <v-chart class="chart" :option="boxOption" autoresize />
    </div>
    <div v-if="trajOption" class="chart-box tall">
      <v-chart class="chart" :option="trajOption" autoresize />
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart, BarChart, BoxplotChart, ScatterChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import VChart from 'vue-echarts'
import { api } from '@/api'

use([
  CanvasRenderer,
  LineChart,
  BarChart,
  BoxplotChart,
  ScatterChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
])

const props = defineProps({
  shared: { type: Object, required: true },
})

const submitting = ref(false)
const jobId = ref('')
const job = ref(null)
let timer = null

const form = reactive({
  total_order: 100000,
  num_steps: 48,
  eval_episodes: 50,
  ppo_timesteps: 8000,
  train_ppo: true,
})

function statusType(s) {
  if (s === 'success') return 'success'
  if (s === 'failed') return 'danger'
  if (s === 'running') return 'warning'
  return 'info'
}

async function startCompare() {
  submitting.value = true
  try {
    const [start_date, end_date] = props.shared.range || []
    const data = await api.rlExecCompare({
      stock_code: props.shared.stock_code,
      start_date,
      end_date,
      total_order: form.total_order,
      num_steps: form.num_steps,
      eval_episodes: form.eval_episodes,
      ppo_timesteps: form.ppo_timesteps,
      train_ppo: form.train_ppo,
    })
    jobId.value = data.job_id
    ElMessage.success(data.message || '已提交拆单对比')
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
  if (job.value.status === 'success' || job.value.status === 'failed') {
    stopPoll()
    if (job.value.status === 'success') ElMessage.success('拆单对比完成')
  }
}

function startPoll() {
  stopPoll()
  refreshJob()
  timer = setInterval(refreshJob, 3000)
}
function stopPoll() {
  if (timer) {
    clearInterval(timer)
    timer = null
  }
}
onBeforeUnmount(stopPoll)

const summaryRows = computed(() => {
  const m = job.value?.metrics_json
  if (!m) return []
  const rows = []
  for (const [key, label] of [
    ['twap', 'TWAP'],
    ['vwap', 'VWAP'],
    ['ppo', 'PPO'],
  ]) {
    const s = m[key]
    if (!s || !s.count) continue
    rows.push({
      name: label,
      count: s.count,
      is_mean: Number(s.is_bps_mean).toFixed(2),
      is_std: Number(s.is_bps_std).toFixed(2),
      slip_mean: Number(s.vwap_slip_bps_mean).toFixed(2),
    })
  }
  return rows
})

function echartsBoxplotPrepare(rawData) {
  // simple five-number summary for each series
  return rawData.map((arr) => {
    const a = [...arr].sort((x, y) => x - y)
    if (!a.length) return [0, 0, 0, 0, 0]
    const q = (p) => {
      const i = (a.length - 1) * p
      const lo = Math.floor(i)
      const hi = Math.ceil(i)
      if (lo === hi) return a[lo]
      return a[lo] * (hi - i) + a[hi] * (i - lo)
    }
    return [a[0], q(0.25), q(0.5), q(0.75), a[a.length - 1]]
  })
}

const boxOption = computed(() => {
  const m = job.value?.metrics_json
  if (!m) return null
  const names = []
  const seriesData = []
  for (const [key, label] of [
    ['twap', 'TWAP'],
    ['vwap', 'VWAP'],
    ['ppo', 'PPO'],
  ]) {
    const list = m[key]?.is_bps_list
    if (list?.length) {
      names.push(label)
      seriesData.push(list)
    }
  }
  if (!names.length) return null
  const boxData = echartsBoxplotPrepare(seriesData)
  return {
    title: { text: '执行缺口分布 (bps)', left: 0, textStyle: { fontSize: 14 } },
    tooltip: { trigger: 'item' },
    grid: { left: 48, right: 24, top: 48, bottom: 32 },
    xAxis: { type: 'category', data: names },
    yAxis: { type: 'value', name: 'bps' },
    series: [{ type: 'boxplot', data: boxData }],
  }
})

const trajOption = computed(() => {
  const traj = job.value?.result_json?.trajectories
  if (!traj) return null
  const names = Object.keys(traj)
  if (!names.length) return null
  const grids = []
  const xAxes = []
  const yAxes = []
  const series = []
  const titles = []
  names.forEach((name, idx) => {
    const t = traj[name]
    const top = idx * 33 + 6
    grids.push({ left: 48, right: 24, top: `${top}%`, height: '24%' })
    xAxes.push({ type: 'category', gridIndex: idx, data: t.steps, show: idx === names.length - 1 })
    yAxes.push({ type: 'value', gridIndex: idx, scale: true, name: name })
    titles.push({ text: `${name} 执行轨迹`, left: 48, top: `${top - 3}%`, textStyle: { fontSize: 12 } })
    series.push({
      type: 'line',
      xAxisIndex: idx,
      yAxisIndex: idx,
      data: t.prices,
      showSymbol: false,
      name: `${name}-price`,
    })
    const execPts = t.steps
      .map((s, i) => (t.exec_qty[i] > 0 ? [i, t.exec_price[i]] : null))
      .filter(Boolean)
    series.push({
      type: 'scatter',
      xAxisIndex: idx,
      yAxisIndex: idx,
      data: execPts,
      symbolSize: 6,
      name: `${name}-exec`,
    })
  })
  return {
    title: titles,
    tooltip: { trigger: 'axis' },
    grid: grids,
    xAxis: xAxes,
    yAxis: yAxes,
    series,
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
  height: 280px;
  margin-bottom: 12px;
}
.chart-box.tall {
  height: 520px;
}
.chart {
  width: 100%;
  height: 100%;
}
</style>
