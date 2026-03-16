<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue'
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

// 页面卸载时清理定时器
onUnmounted(() => {
  if (pollTimer.value) {
    clearInterval(pollTimer.value)
    pollTimer.value = null
  }
})

onMounted(async () => {
  try {
    await strategyStore.fetchConfig()
    syncSymbols()
  } catch (error) {
    console.error('加载策略配置失败:', error)
    showToast('加载策略配置失败，请稍后重试')
  }
})

async function syncSymbols() {
  try {
    await strategyStore.fetchConfig()
    const codes = strategyStore.config.symbols.map((s) => s.code)
    selectedSymbols.value = [...codes]
    showToast(`已同步 ${codes.length} 个品种`)
  } catch (error) {
    console.error('同步品种失败:', error)
    showToast('同步品种失败，请稍后重试')
  }
}

function validateDates() {
  if (!startDate.value) {
    dateError.value = true
    showToast('请选择开始日期')
    return false
  }
  if (!endDate.value) {
    dateError.value = true
    showToast('请选择结束日期')
    return false
  }
  if (startDate.value > endDate.value) {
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
  if (!initialCapital.value || initialCapital.value < 1000 || initialCapital.value > 99999999) {
    showToast('初始资金需在 1000～99999999 之间')
    return
  }
  showPwd.value = true
}

async function onPwdConfirm(password: string) {
  if (!password) {
    showToast('请输入密码')
    return
  }
  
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
    
    if (!r || !r.data) {
      throw new Error('无效的响应数据')
    }
    
    if (r.data.code !== 0) {
      showToast(r.data.msg || '提交失败')
      loading.value = false
      return
    }
    
    if (!r.data.data || typeof r.data.data.task_id !== 'number') {
      throw new Error('无效的任务ID')
    }
    
    taskId.value = r.data.data.task_id
    showToast('操作成功')
    pollResult()
  } catch (error) {
    console.error('提交回测任务失败:', error)
    showToast('请求失败，请稍后重试')
    loading.value = false
  }
}

function pollResult() {
  if (!taskId.value) {
    loading.value = false
    return
  }
  
  const poll = async () => {
    try {
      const r = await getBacktestResult(taskId.value!)
      
      if (!r || !r.data) {
        throw new Error('无效的响应数据')
      }
      
      if (r.data.code === 0 && r.data.data) {
        result.value = r.data.data
        
        if (r.data.data.status === 'completed') {
          showToast('回测完成')
        } else if (r.data.data.status === 'failed') {
          showToast('回测失败')
        }
        
        if (r.data.data.status === 'completed' || r.data.data.status === 'failed') {
          if (pollTimer.value) {
            clearInterval(pollTimer.value)
            pollTimer.value = null
          }
          loading.value = false
        }
      }
    } catch (error) {
      console.error('获取回测结果失败:', error)
      // 不显示错误提示，避免干扰用户
    }
  }
  
  poll()
  pollTimer.value = setInterval(poll, 2000)
}

async function onDownloadCsv() {
  if (!taskId.value) {
    showToast('无回测任务')
    return
  }
  
  if (!result.value?.download_url) {
    showToast('暂无下载链接')
    return
  }
  
  try {
    await downloadBacktestCsv(taskId.value)
    showToast('下载已开始')
  } catch (error) {
    console.error('下载回测报告失败:', error)
    showToast('下载失败，请稍后重试')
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
      <div v-if="result.stats" style="display: flex; justify-content: space-between; margin-bottom:8px;">
        <span>初始资金: ¥{{ (result.stats.initial_capital as number).toLocaleString() }}</span>
        <span>最终资金: ¥{{ (result.stats.final_capital as number).toLocaleString() }}</span>
      </div>
      <div v-if="result.stats" style="display: flex; justify-content: space-between; margin-bottom:8px;">
        <span>总盈亏: ¥{{ (result.stats.total_pnl as number).toLocaleString() }}</span>
        <span>最大回撤: {{ ((result.stats.max_drawdown as number) * 100).toFixed(1) }}%</span>
      </div>
      <div v-if="result.stats" style="display: flex; justify-content: space-between; margin-bottom:12px;">
        <span>平均盈利: ¥{{ (result.stats.avg_win as number).toFixed(2) }}</span>
        <span>平均亏损: ¥{{ (result.stats.avg_loss as number).toFixed(2) }}</span>
      </div>
      <div v-if="result.stats" style="margin-bottom:12px;">
        <span>盈亏比: {{ (result.stats.profit_factor as number).toFixed(2) }}</span>
      </div>
      <a v-if="result.download_url && taskId" href="#" style="display:block; text-align:center; padding:8px; background:#2563eb; color:#fff; border-radius:30px; text-decoration:none;" @click.prevent="onDownloadCsv">下载 CSV 报告</a>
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
/* 头部样式 */
.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 24px;
  padding: 0 4px;
  position: sticky;
  top: 0;
  background: var(--color-bg-light);
  z-index: 10;
  padding-top: 12px;
  padding-bottom: 12px;
  margin-bottom: 16px;
  border-bottom: 1px solid var(--color-border);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
}

.header-title {
  font-size: 26px;
  font-weight: 700;
  color: #0f172a;
  letter-spacing: -0.5px;
}

.header-icon {
  width: 44px;
  height: 44px;
  font-size: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 16px;
  background: #f1f5f9;
  cursor: pointer;
  transition: all 0.2s;
  -webkit-tap-highlight-color: transparent;
}

.header-icon:active {
  background: #e2e8f0;
  transform: scale(0.96);
}

.header-icon.disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
}

/* 卡片样式 */
.card {
  background: #ffffff;
  border-radius: 24px;
  padding: 20px;
  margin-bottom: 20px;
  border: 1px solid #f1f5f9;
  box-shadow: 0 4px 12px rgba(0,0,0,0.02);
  transition: all 0.3s;
}

.card:hover {
  box-shadow: 0 8px 20px rgba(0,0,0,0.04);
  transform: translateY(-2px);
}

/* 模态框字段 */
.modal-field {
  margin-bottom: 20px;
}

.modal-label {
  font-size: 14px;
  color: #64748b;
  margin-bottom: 8px;
  font-weight: 500;
  display: block;
}

.modal-input {
  width: 100%;
  padding: 16px 18px;
  border: 1px solid #e2e8f0;
  border-radius: 18px;
  font-size: 16px;
  background: #f8fafc;
  transition: all 0.2s;
  -webkit-appearance: none;
  -moz-appearance: none;
  appearance: none;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
}

.modal-input:focus {
  outline: none;
  border-color: #2563eb;
  box-shadow: 0 0 0 3px rgba(37,99,235,0.1);
  background: white;
}

.input-error {
  border-color: #ef4444 !important;
  box-shadow: 0 0 0 3px rgba(239,68,68,0.1) !important;
}

/* 选择框 */
.modal-select {
  width: 100%;
  padding: 16px 18px;
  border: 1px solid #e2e8f0;
  border-radius: 18px;
  font-size: 16px;
  background: #f8fafc;
  transition: all 0.2s;
  -webkit-appearance: none;
  -moz-appearance: none;
  appearance: none;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
  height: 140px;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
}

.modal-select:focus {
  outline: none;
  border-color: #2563eb;
  box-shadow: 0 0 0 3px rgba(37,99,235,0.1);
  background: white;
}

/* 回测结果 */
#backtestProgress {
  text-align: center;
  padding: 24px;
  color: #2563eb;
  font-weight: 500;
  background: #f0f9ff;
  border-radius: 16px;
  margin-bottom: 20px;
  border: 1px solid #dbeafe;
}

.backtest-result {
  background: #f8fafc;
  border-radius: 20px;
  padding: 20px;
  margin-top: 20px;
  border: 1px solid #f1f5f9;
  transition: all 0.3s;
}

.backtest-result:hover {
  box-shadow: 0 4px 12px rgba(0,0,0,0.04);
  transform: translateY(-2px);
}

.backtest-result a {
  color: #2563eb;
  text-decoration: none;
  font-weight: 600;
  transition: all 0.2s;
  display: block;
  text-align: center;
  padding: 12px;
  background: #2563eb;
  color: white;
  border-radius: 32px;
  margin-top: 16px;
  box-shadow: 0 4px 12px rgba(37,99,235,0.2);
}

.backtest-result a:active {
  background: #1d4ed8;
  transform: scale(0.98);
}

/* Safari specific styles */
@media screen and (-webkit-min-device-pixel-ratio: 0) {
  /* Fix input fields on Safari */
  input[type="date"],
  input[type="number"] {
    -webkit-appearance: none;
  }
  
  /* Fix number input */
  input[type="number"]::-webkit-inner-spin-button,
  input[type="number"]::-webkit-outer-spin-button {
    -webkit-appearance: none;
    margin: 0;
  }
  
  /* Improve button tap area */
  .header-icon,
  .backtest-result a {
    -webkit-tap-highlight-color: transparent;
  }
  
  /* Improve scroll performance */
  .modal-select {
    -webkit-overflow-scrolling: touch;
  }
  
  /* Improve text rendering */
  .header-title {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
  }
  
  /* Fix select dropdown */
  select {
    -webkit-appearance: none;
  }
}

/* iPhone 13 specific adjustments */
@media screen and (-max-width: 390px) {
  .header {
    margin-bottom: 20px;
  }
  
  .header-title {
    font-size: 24px;
  }
  
  .header-icon {
    width: 40px;
    height: 40px;
  }
  
  .card {
    padding: 18px;
    margin-bottom: 16px;
  }
  
  .modal-field {
    margin-bottom: 16px;
  }
  
  .modal-input {
    padding: 14px 16px;
  }
  
  .modal-select {
    padding: 14px 16px;
    height: 120px;
  }
  
  #backtestProgress {
    padding: 20px;
    margin-bottom: 16px;
  }
  
  .backtest-result {
    padding: 18px;
    margin-top: 16px;
  }
  
  .backtest-result a {
    padding: 10px;
    margin-top: 12px;
  }
}
</style>
