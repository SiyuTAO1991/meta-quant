<template>
  <div class="panel">
    <el-form :model="form" label-width="100px">
      <el-row :gutter="16">
        <el-col :xs="24" :md="12">
          <el-form-item label="训练模型">
              <el-select v-model="form.model_job_id" filterable clearable placeholder="选择含持仓、成交量、MACD 的模型" style="width: 100%">
              <el-option
                v-for="m in models"
                :key="m.job_id"
                :label="`${m.stock_code} · ${m.job_id.slice(0, 8)} · ${m.finish_time || m.create_time}`"
                :value="m.job_id"
              />
            </el-select>
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="8">
          <el-form-item label="OOS 区间">
            <el-date-picker
              v-model="form.oos_range"
              type="daterange"
              value-format="YYYY-MM-DD"
              start-placeholder="开始"
              end-placeholder="结束"
              style="width: 100%"
            />
          </el-form-item>
        </el-col>
        <el-col :xs="24" :md="4">
          <el-form-item label-width="0">
            <el-button type="primary" :loading="loading" style="width: 100%" @click="runBacktest">开始回测</el-button>
          </el-form-item>
        </el-col>
      </el-row>
    </el-form>

    <el-row v-if="result" :gutter="16" class="mb">
      <el-col :md="12">
        <el-card shadow="never" header="DQN 策略">
          <el-descriptions :column="2" size="small">
            <el-descriptions-item label="总收益">{{ pct(result.metrics_dqn?.total_return) }}</el-descriptions-item>
            <el-descriptions-item label="年化">{{ pct(result.metrics_dqn?.annual_return) }}</el-descriptions-item>
            <el-descriptions-item label="夏普">{{ fmt(result.metrics_dqn?.sharpe) }}</el-descriptions-item>
            <el-descriptions-item label="最大回撤">{{ pct(result.metrics_dqn?.max_drawdown) }}</el-descriptions-item>
            <el-descriptions-item label="卡玛">{{ fmt(result.metrics_dqn?.calmar) }}</el-descriptions-item>
            <el-descriptions-item label="买卖次数">{{ result.buy_count }} / {{ result.sell_count }}</el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-col>
      <el-col :md="12">
        <el-card shadow="never" header="买入持有">
          <el-descriptions :column="2" size="small">
            <el-descriptions-item label="总收益">{{ pct(result.metrics_bh?.total_return) }}</el-descriptions-item>
            <el-descriptions-item label="年化">{{ pct(result.metrics_bh?.annual_return) }}</el-descriptions-item>
            <el-descriptions-item label="夏普">{{ fmt(result.metrics_bh?.sharpe) }}</el-descriptions-item>
            <el-descriptions-item label="最大回撤">{{ pct(result.metrics_bh?.max_drawdown) }}</el-descriptions-item>
          </el-descriptions>
        </el-card>
      </el-col>
    </el-row>

    <div v-if="priceOption" class="chart-box">
      <v-chart class="chart" :option="priceOption" autoresize />
    </div>
    <div v-if="navOption" class="chart-box">
      <v-chart class="chart" :option="navOption" autoresize />
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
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
  refreshKey: { type: Number, default: 0 },
})

const loading = ref(false)
const models = ref([])
const result = ref(null)
const form = reactive({
  model_job_id: '',
  oos_range: ['2026-06-01', '2026-12-31'],
})

function fmt(v) {
  return v == null ? '-' : Number(v).toFixed(3)
}
function pct(v) {
  return v == null ? '-' : `${(Number(v) * 100).toFixed(2)}%`
}

async function loadModels() {
  models.value = (await api.rlModels({ stock_code: props.shared.stock_code || '' })) || []
  if (!form.model_job_id && models.value.length) {
    form.model_job_id = models.value[0].job_id
  }
}

async function runBacktest() {
  if (!form.model_job_id) {
    ElMessage.warning('请先选择已训练的 DQN 模型')
    return
  }
  loading.value = true
  try {
    const [start_date, end_date] = form.oos_range || []
    result.value = await api.rlDqnBacktest({
      stock_code: props.shared.stock_code,
      start_date,
      end_date,
      model_job_id: form.model_job_id,
      lookback: props.shared.lookback || 5,
      norm_window: props.shared.norm_window || 252,
      commission: props.shared.commission,
      stamp_tax: props.shared.stamp_tax,
      initial_cash: props.shared.initial_cash,
    })
    ElMessage.success('回测完成')
  } catch {
    /* interceptor */
  } finally {
    loading.value = false
  }
}

const priceOption = computed(() => {
  const c = result.value?.curve
  if (!c?.prices?.length) return null
  const buys = []
  const sells = []
  c.actions.forEach((a, i) => {
    if (a === 1) buys.push([i, c.prices[i]])
    if (a === 2) sells.push([i, c.prices[i]])
  })
  return {
    title: { text: '价格与交易信号', left: 0, textStyle: { fontSize: 14 } },
    tooltip: { trigger: 'axis' },
    legend: { data: ['收盘价', '买入', '卖出'] },
    grid: { left: 48, right: 24, top: 48, bottom: 32 },
    xAxis: { type: 'category', data: c.prices.map((_, i) => i) },
    yAxis: { type: 'value', scale: true },
    series: [
      { name: '收盘价', type: 'line', data: c.prices, showSymbol: false },
      { name: '买入', type: 'scatter', data: buys, symbolSize: 8, itemStyle: { color: '#e74c3c' } },
      { name: '卖出', type: 'scatter', data: sells, symbolSize: 8, itemStyle: { color: '#2ecc71' } },
    ],
  }
})

const navOption = computed(() => {
  const c = result.value?.curve
  if (!c?.navs?.length) return null
  const n0 = c.navs[0] || 1
  const b0 = c.bh_navs?.[0] || 1
  return {
    title: { text: '净值对比：DQN vs 买入持有', left: 0, textStyle: { fontSize: 14 } },
    tooltip: { trigger: 'axis' },
    legend: { data: ['DQN', '买入持有'] },
    grid: { left: 48, right: 24, top: 48, bottom: 32 },
    xAxis: { type: 'category', data: c.navs.map((_, i) => i) },
    yAxis: { type: 'value', scale: true },
    series: [
      { name: 'DQN', type: 'line', showSymbol: false, data: c.navs.map((n) => n / n0) },
      { name: '买入持有', type: 'line', showSymbol: false, data: (c.bh_navs || []).map((n) => n / b0) },
    ],
  }
})

onMounted(loadModels)
watch(() => props.refreshKey, loadModels)
watch(() => props.shared.stock_code, loadModels)
</script>

<style scoped>
.panel {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 16px;
}
.mb {
  margin-bottom: 12px;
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
