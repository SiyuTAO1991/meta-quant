<template>
  <div class="page">
    <div class="page-header">
      <div>
        <h2>RL 交易策略</h2>
        <p>DQN 状态：近几日开高低收、成交量、标准化后的 MACD 柱，以及当前持仓 · 样本外回测 · 智能拆单</p>
      </div>
    </div>

    <div class="panel shared">
      <el-form :model="shared" label-width="96px" class="cfg-form">
        <el-row :gutter="16">
          <el-col :xs="24" :md="8">
            <el-form-item label="股票代码">
              <el-input v-model="shared.stock_code" clearable placeholder="510050.SH" />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="10">
            <el-form-item label="样本区间">
              <el-date-picker
                v-model="shared.range"
                type="daterange"
                value-format="YYYY-MM-DD"
                start-placeholder="开始"
                end-placeholder="结束"
                style="width: 100%"
              />
            </el-form-item>
          </el-col>
          <el-col :xs="24" :md="6">
            <el-form-item label="初始资金">
              <el-input-number v-model="shared.initial_cash" :min="10000" :step="100000" style="width: 100%" />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
    </div>

    <el-tabs v-model="activeTab" class="rl-tabs">
      <el-tab-pane label="环境验证" name="env">
        <EnvSmokePanel :shared="shared" />
      </el-tab-pane>
      <el-tab-pane label="DQN择时训练" name="train">
        <DqnTrainPanel :shared="shared" @trained="onTrained" />
      </el-tab-pane>
      <el-tab-pane label="择时回测" name="backtest">
        <TimingBacktestPanel :shared="shared" :refresh-key="modelRefresh" />
      </el-tab-pane>
      <el-tab-pane label="智能拆单" name="execution">
        <ExecutionPanel :shared="shared" />
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { api } from '@/api'
import EnvSmokePanel from '@/views/rl/EnvSmokePanel.vue'
import DqnTrainPanel from '@/views/rl/DqnTrainPanel.vue'
import TimingBacktestPanel from '@/views/rl/TimingBacktestPanel.vue'
import ExecutionPanel from '@/views/rl/ExecutionPanel.vue'

const activeTab = ref('env')
const modelRefresh = ref(0)

const shared = reactive({
  stock_code: '000001.SZ',
  range: ['2026-01-01', '2026-12-31'],
  initial_cash: 1000000,
  commission: 0.00015,
  stamp_tax: 0.0005,
  lookback: 5,
  norm_window: 60,
})

function onTrained() {
  modelRefresh.value += 1
}

onMounted(async () => {
  try {
    const meta = await api.rlMeta()
    if (meta?.default_stock_code) shared.stock_code = meta.default_stock_code
    if (meta?.default_start_date && meta?.default_end_date) {
      shared.range = [meta.default_start_date, meta.default_end_date]
    }
    if (meta?.default_initial_cash) shared.initial_cash = meta.default_initial_cash
    if (meta?.default_commission != null) shared.commission = meta.default_commission
    if (meta?.default_stamp_tax != null) shared.stamp_tax = meta.default_stamp_tax
  } catch {
    /* ignore */
  }
})
</script>

<style scoped>
.page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.page-header h2 {
  margin: 0 0 4px;
  font-size: 22px;
}
.page-header p {
  margin: 0;
  color: #64748b;
  font-size: 13px;
}
.panel {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  padding: 16px 18px;
}
.shared {
  padding-bottom: 4px;
}
.rl-tabs :deep(.el-tabs__content) {
  padding-top: 8px;
}
.cfg-form {
  margin: 0;
}
</style>
