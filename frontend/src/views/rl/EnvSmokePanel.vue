<template>
  <div class="panel">
    <div class="toolbar">
      <el-form :inline="true" :model="form">
        <el-form-item label="回看天数">
          <el-input-number v-model="form.lookback" :min="1" :max="60" />
        </el-form-item>
        <el-form-item label="标准化窗口">
          <el-input-number v-model="form.norm_window" :min="20" :max="500" :step="10" />
        </el-form-item>
        <el-form-item label="随机种子">
          <el-input-number v-model="form.seed" :min="0" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="loading" @click="runSmoke">随机 Agent 跑通</el-button>
        </el-form-item>
      </el-form>
    </div>

    <el-descriptions v-if="result" :column="4" border size="small" class="desc">
      <el-descriptions-item label="K线数">{{ result.bars }}</el-descriptions-item>
      <el-descriptions-item label="步数">{{ result.steps }}</el-descriptions-item>
      <el-descriptions-item label="累计奖励">{{ fmt(result.total_reward) }}</el-descriptions-item>
      <el-descriptions-item label="收益率">{{ pct(result.return) }}</el-descriptions-item>
      <el-descriptions-item label="最终净值">{{ money(result.final_nav) }}</el-descriptions-item>
      <el-descriptions-item label="观测维">{{ result.observation_dim }}</el-descriptions-item>
      <el-descriptions-item label="动作数">{{ result.action_dim }}</el-descriptions-item>
      <el-descriptions-item label="区间">{{ result.start }} ~ {{ result.end }}</el-descriptions-item>
    </el-descriptions>

    <div v-if="priceOption" class="chart-box">
      <v-chart class="chart" :option="priceOption" autoresize />
    </div>
    <div v-if="navOption" class="chart-box">
      <v-chart class="chart" :option="navOption" autoresize />
    </div>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { use } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { LineChart, ScatterChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, LegendComponent } from 'echarts/components'
import VChart from 'vue-echarts'
import { api } from '@/api'

use([CanvasRenderer, LineChart, ScatterChart, GridComponent, TooltipComponent, LegendComponent])

const props = defineProps({
  shared: { type: Object, required: true },
})

const loading = ref(false)
const result = ref(null)
const form = reactive({
  lookback: 5,
  norm_window: 60,
  seed: 42,
})

function fmt(v) {
  return v == null ? '-' : Number(v).toFixed(4)
}
function pct(v) {
  return v == null ? '-' : `${(Number(v) * 100).toFixed(2)}%`
}
function money(v) {
  return v == null ? '-' : Number(v).toLocaleString('zh-CN', { maximumFractionDigits: 0 })
}

async function runSmoke() {
  loading.value = true
  try {
    const [start_date, end_date] = props.shared.range || []
    result.value = await api.rlEnvSmoke({
      stock_code: props.shared.stock_code,
      start_date,
      end_date,
      lookback: form.lookback,
      norm_window: form.norm_window,
      commission: props.shared.commission,
      stamp_tax: props.shared.stamp_tax,
      initial_cash: props.shared.initial_cash,
      seed: form.seed,
    })
    ElMessage.success('环境验证完成')
  } catch {
    /* interceptor */
  } finally {
    loading.value = false
  }
}

const priceOption = computed(() => {
  const t = result.value?.trajectory
  if (!t?.prices?.length) return null
  const buys = []
  const sells = []
  t.actions.forEach((a, i) => {
    if (a === 1) buys.push([i, t.prices[i]])
    if (a === 2) sells.push([i, t.prices[i]])
  })
  return {
    title: { text: '随机 Agent 价格与买卖点', left: 0, textStyle: { fontSize: 14 } },
    tooltip: { trigger: 'axis' },
    legend: { data: ['收盘价', '买入', '卖出'] },
    grid: { left: 48, right: 24, top: 48, bottom: 32 },
    xAxis: { type: 'category', data: t.steps.map((_, i) => i) },
    yAxis: { type: 'value', scale: true },
    series: [
      { name: '收盘价', type: 'line', data: t.prices, showSymbol: false, lineStyle: { width: 1.2 } },
      { name: '买入', type: 'scatter', data: buys, symbolSize: 8, itemStyle: { color: '#e74c3c' } },
      { name: '卖出', type: 'scatter', data: sells, symbolSize: 8, itemStyle: { color: '#2ecc71' } },
    ],
  }
})

const navOption = computed(() => {
  const t = result.value?.trajectory
  if (!t?.navs?.length) return null
  const nav0 = t.navs[0] || 1
  const px0 = t.prices[0] || 1
  return {
    title: { text: '净值 vs 买入持有', left: 0, textStyle: { fontSize: 14 } },
    tooltip: { trigger: 'axis' },
    legend: { data: ['策略净值', '买入持有'] },
    grid: { left: 48, right: 24, top: 48, bottom: 32 },
    xAxis: { type: 'category', data: t.steps.map((_, i) => i) },
    yAxis: { type: 'value', scale: true },
    series: [
      {
        name: '策略净值',
        type: 'line',
        showSymbol: false,
        data: t.navs.map((n) => n / nav0),
      },
      {
        name: '买入持有',
        type: 'line',
        showSymbol: false,
        data: t.prices.map((p) => p / px0),
      },
    ],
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
.toolbar {
  margin-bottom: 12px;
}
.desc {
  margin-bottom: 16px;
}
.chart-box {
  height: 320px;
  margin-bottom: 12px;
}
.chart {
  width: 100%;
  height: 100%;
}
</style>
