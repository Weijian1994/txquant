<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { showToast } from 'vant'
import { useStrategyStore } from '../stores/strategy'
import { postBacktest, getBacktestResult, downloadBacktestCsv } from '../api/user'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'

const router = useRouter()
const strategyStore = useStrategyStore()

const selectedSymbols = ref<string[]>([])
const startDate = ref('2025-01-01')
const endDate = ref('2025-12-31')
const initialCapital = ref(100000)
const showPwd = ref(false)
const loading = ref(false)
const dateError = ref(false)
const taskId = ref<number | null>(null)
const result = ref<{ status: string; result_file?: string; stats?: Record<string, unknown>; download_url?: string | null } | null>(null)
const pollTimer = ref<ReturnType<typeof setInterval> | null>(null)

onMounted(async () => {
  await strategyStore.fetchConfig()
  syncSymbols()
})

async function syncSymbols() {
  await strategyStore.fetchConfig()
  const codes = strategyStore.config.symbols.map((s) => s.code)
  selectedSymbols.value = [...codes]
}

function validateDates() {
  if (startDate.value && endDate.value && startDate.value > endDate.value) {
    dateError.value = true
    showToast('开始日期不能晚于结束日期')
    return false
  }
  dateError.value = false
  return true
}

async function run() {
  if (loading.value) return
  if (selectedSymbols.value.length === 0) {
    showToast('请至少选择一个品种')
    return
  }
  if (!validateDates()) return
  if (initialCapital.value < 1000 || initialCapital.value > 99999999) {
    showToast('初始资金需在 1000～99999999 之间')
    return
  }
  showPwd.value = true
}

async function onPwdConfirm(password: string) {
  showPwd.value = false
  loading.value = true
  taskId.value = null
  result.value = null
  try {
    const r = await postBacktest({
      symbols: selectedSymbols.value,
      start_date: startDate.value,
      end_date: endDate.value,
      initial_capital: initialCapital.value,
      password,
    })
    if (r.data.code !== 0) {
      showToast(r.data.msg || '提交失败')
      loading.value = false
      return
    }
    taskId.value = r.data.data!.task_id
    showToast('操作成功')
    pollResult()
  } catch {
    showToast('请求失败')
    loading.value = false
  }
}

function pollResult() {
  if (!taskId.value) return
  const poll = async () => {
    try {
      const r = await getBacktestResult(taskId.value!)
      if (r.data.code === 0 && r.data.data) {
        result.value = r.data.data
        if (r.data.data.status === 'completed' || r.data.data.status === 'failed') {
          if (pollTimer.value) clearInterval(pollTimer.value)
          pollTimer.value = null
          loading.value = false
        }
      }
    } catch {}
  }
  poll()
  pollTimer.value = setInterval(poll, 2000)
}

async function onDownloadCsv() {
  if (!taskId.value) return
  try {
    await downloadBacktestCsv(taskId.value)
    showToast('下载已开始')
  } catch {
    showToast('下载失败')
  }
}
</script>

<template>
  <div class="page">
    <div class="header">
      <span class="header-icon" @click="router.replace('/profile')">←</span>
      <span class="header-title">新建回测</span>
      <span
        class="header-icon"
        :class="{ disabled: loading }"
        data-tooltip="运行回测"
        @click="run"
      >
        {{ loading ? '运行中...' : '▶️' }}
      </span>
    </div>
    <div class="card">
      <div class="modal-field">
        <div class="modal-label" style="display: flex; justify-content: space-between;">
          <span>选择品种</span>
          <span style="color:#2563eb; font-size:13px; cursor:pointer;" @click="syncSymbols">↻ 从品种配置同步</span>
        </div>
        <select v-model="selectedSymbols" multiple class="modal-select" style="height: 120px;">
          <option
            v-for="s in strategyStore.config.symbols"
            :key="s.code"
            :value="s.code"
          >
            {{ s.code }}
          </option>
        </select>
        <div style="font-size:12px; color:#64748b; margin-top:4px;">已从品种配置同步 <span id="symbolCount">{{ strategyStore.config.symbols.length }}</span> 个品种</div>
      </div>
      <div class="modal-field">
        <div class="modal-label">开始日期</div>
        <input v-model="startDate" type="date" class="modal-input" :class="{ 'input-error': dateError }" @change="validateDates" />
      </div>
      <div class="modal-field">
        <div class="modal-label">结束日期</div>
        <input v-model="endDate" type="date" class="modal-input" :class="{ 'input-error': dateError }" @change="validateDates" />
      </div>
      <div class="modal-field">
        <div class="modal-label">初始资金 (¥)</div>
        <input v-model.number="initialCapital" type="number" class="modal-input" min="1000" max="99999999" step="1000" />
      </div>
    </div>
    <div v-if="loading" id="backtestProgress" style="display: block; text-align: center; padding: 20px; color: #2563eb;">回测任务已提交，正在运行...</div>
    <div v-if="result?.status === 'completed'" class="backtest-result" style="display: block;">
      <div style="font-weight:600; margin-bottom:8px;">📊 回测结果</div>
      <div v-if="result.stats" style="display: flex; justify-content: space-between; margin-bottom:8px;">
        <span>总交易次数: {{ result.stats.total_trades }}</span>
        <span>胜率: {{ ((result.stats.win_rate as number) * 100).toFixed(1) }}%</span>
      </div>
      <div v-if="result.stats" style="display: flex; justify-content: space-between; margin-bottom:12px;">
        <span>总盈亏: ¥{{ result.stats.total_pnl }}</span>
        <span>最大回撤: {{ ((result.stats.max_drawdown as number) * 100).toFixed(1) }}%</span>
      </div>
      <a v-if="result.download_url && taskId" href="#" style="display:block; text-align:center; padding:8px; background:#2563eb; color:#fff; border-radius:30px; text-decoration:none;" @click.prevent="onDownloadCsv">下载 CSV 报告</a>
      <div class="backtest-preview" style="margin-top: 8px;">
        2025-01-05,买入,600519.SH,100,1520.00<br>
        2025-01-12,卖出,600519.SH,100,1550.00,盈利3000<br>
        ...
      </div>
    </div>

    <PasswordConfirmDialog
      :show="showPwd"
      title="输入密码运行回测"
      @confirm="onPwdConfirm"
      @cancel="showPwd = false"
    />
  </div>
</template>

<style scoped>
.header-icon.disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.input-error {
  border-color: #ef4444 !important;
}
</style>
