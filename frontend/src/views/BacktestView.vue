<script setup lang="ts">
defineOptions({
  name: 'Backtest'
})

import { ref, onMounted, onUnmounted, onActivated, onDeactivated } from 'vue'
import { useRouter } from 'vue-router'
import { showToast } from 'vant'
import { useStrategyStore } from '../stores/strategy'
import { postBacktest, getBacktestResult, downloadBacktestCsv } from '../api/user'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'
import { useLoading } from '../composables/useLoading'
import LoadingComponent from '../components/LoadingComponent.vue'

const router = useRouter()
const strategyStore = useStrategyStore()

// 加载状态管理
const { isLoading, showLoading, hideLoading, withLoading } = useLoading()

const selectedSymbols = ref<string[]>([])
const calculateStartDate = () => {
  const date = new Date()
  date.setFullYear(date.getFullYear() - 1)
  return date.toISOString().slice(0, 10)
}

const startDate = ref(calculateStartDate())
const endDate = ref(new Date().toISOString().slice(0, 10))
const initialCapital = ref(100000)
const showPwd = ref(false)
const dateError = ref(false)
const taskId = ref<number | null>(null)
const result = ref<{ status: string; result_file?: string; stats?: Record<string, unknown>; download_url?: string | null } | null>(null)
const pollTimer = ref<ReturnType<typeof setInterval> | null>(null)
const isRunning = ref(false)

// 页面卸载时清理定时器
onUnmounted(() => {
  if (pollTimer.value) {
    clearInterval(pollTimer.value)
    pollTimer.value = null
  }
})

onMounted(async () => {
  await loadStrategyConfig()
})

// 组件激活时重新加载数据
onActivated(async () => {
  await loadStrategyConfig()
})

// 组件失活时清理资源
onDeactivated(() => {
  if (pollTimer.value) {
    clearInterval(pollTimer.value)
    pollTimer.value = null
  }
})

// 加载策略配置
async function loadStrategyConfig() {
  try {
    await withLoading(async () => {
      await strategyStore.fetchConfig()
      syncSymbols(false) // 首次加载不显示提示
    }, { type: 'fullscreen' })
  } catch (error) {
    console.error('加载策略配置失败:', error)
    showToast('加载策略配置失败，请稍后重试')
  }
}

async function syncSymbols(showNotification = true) {
  try {
    await withLoading(async () => {
      await strategyStore.fetchConfig()
      const codes = strategyStore.config.symbols.map((s) => s.code)
      selectedSymbols.value = [...codes]
      if (showNotification) {
        showToast(`已同步 ${codes.length} 个品种`)
      }
    }, { message: '同步品种中...' })
  } catch (error) {
    console.error('同步品种失败:', error)
    showToast('同步品种失败，请稍后重试')
  }
}

// 切换品种选择
function toggleSymbol(code: string) {
  const index = selectedSymbols.value.indexOf(code)
  if (index > -1) {
    selectedSymbols.value.splice(index, 1)
  } else {
    selectedSymbols.value.push(code)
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
  if (isRunning.value) return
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
  taskId.value = null
  result.value = null
  
  try {
    await withLoading(async () => {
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
        return
      }
      
      if (!r.data.data || typeof r.data.data.task_id !== 'number') {
        throw new Error('无效的任务ID')
      }
      
      taskId.value = r.data.data.task_id
      showToast('操作成功')
      pollResult()
    }, { message: '提交回测任务中...' })
  } catch (error) {
    console.error('提交回测任务失败:', error)
    showToast('请求失败，请稍后重试')
  }
}

function pollResult() {
  if (!taskId.value) {
    isRunning.value = false
    return
  }
  
  isRunning.value = true
  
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
          isRunning.value = false
        } else if (r.data.data.status === 'failed') {
          showToast('回测失败')
          isRunning.value = false
        }
        
        if (r.data.data.status === 'completed' || r.data.data.status === 'failed') {
          if (pollTimer.value) {
            clearInterval(pollTimer.value)
            pollTimer.value = null
          }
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
    await withLoading(async () => {
      await downloadBacktestCsv(taskId.value)
      showToast('下载已开始')
    }, { message: '下载回测报告中...' })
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
        :class="{ disabled: isRunning }"
        data-tooltip="运行回测"
        @click="run"
      >
        <span v-if="isRunning" class="loading-icon">⟳</span>
        <span v-else>▶️</span>
      </span>
    </div>
    
    <!-- 加载状态 -->
    <LoadingComponent v-if="isLoading" text="加载策略配置..." />
    
    <div class="card">
      <div class="modal-field">
        <div class="modal-label" style="display: flex; justify-content: space-between;">
          <span>选择品种</span>
          <span style="color:#2563eb; font-size:14px; cursor:pointer; display: flex; align-items: center; gap: 4px;" @click="syncSymbols"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="display: flex; align-items: center; justify-content: center;"><polyline points="23 4 23 10 17 10"></polyline><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"></path></svg> 从品种配置同步</span>
        </div>
        <div class="symbol-select-container">
          <div
            v-for="s in strategyStore.config.symbols"
            :key="s.code"
            class="symbol-option"
            :class="{ 'symbol-option-selected': selectedSymbols.includes(s.code) }"
            @click="toggleSymbol(s.code)"
          >
            <span class="symbol-checkbox"></span>
            <span class="symbol-label">{{ s.code }}</span>
          </div>
        </div>
        <div style="font-size:12px; color:#64748b; margin-top:4px; line-height:1.4;">已从品种配置同步 <span id="symbolCount">{{ strategyStore.config.symbols.length }}</span> 个品种</div>
      </div>
      <div class="modal-field">
        <div class="modal-label">初始资金 (¥)</div>
        <input v-model.number="initialCapital" type="number" class="modal-input" min="1000" max="99999999" step="1000" />
      </div>
      <div class="modal-field">
        <div class="modal-label">开始日期</div>
        <input v-model="startDate" type="date" class="modal-input" :class="{ 'input-error': dateError }" @change="validateDates" />
      </div>
      <div class="modal-field">
        <div class="modal-label">结束日期</div>
        <input v-model="endDate" type="date" class="modal-input" :class="{ 'input-error': dateError }" @change="validateDates" />
      </div>
    </div>
    <div v-if="isLoading" id="backtestProgress" style="display: block; text-align: center; padding: 20px; color: #2563eb;">回测任务已提交，正在运行...</div>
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
        <span>总盈亏: <span :class="(result.stats.total_pnl as number) >= 0 ? 'profit-positive' : 'profit-negative'">¥{{ (result.stats.total_pnl as number).toLocaleString() }}</span></span>
        <span>最大回撤: {{ ((result.stats.max_drawdown as number) * 100).toFixed(1) }}%</span>
      </div>
      <div v-if="result.stats" style="display: flex; justify-content: space-between; margin-bottom:12px;">
        <span>平均盈利: <span class="profit-positive">¥{{ (result.stats.avg_win as number).toFixed(2) }}</span></span>
        <span>平均亏损: <span class="profit-negative">¥{{ (result.stats.avg_loss as number).toFixed(2) }}</span></span>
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
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  z-index: 100;
  width: 100%;
  max-width: 390px;
  margin: 0 auto;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  transition: all var(--transition-normal);
  background: var(--color-bg-overlay);
  backdrop-filter: blur(20px) saturate(180%);
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  box-shadow: var(--shadow-header);
  border-bottom: 1px solid rgba(0, 0, 0, 0.05);
  padding: var(--space-md);
  padding-top: calc(var(--space-md) + var(--safe-area-inset-top));
}

.header-title {
  font-size: 24px;
  font-weight: 700;
  letter-spacing: -0.5px;
  background: linear-gradient(145deg, #1e3a8a, #2563eb);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
  transition: all 0.2s ease;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  flex: 1;
  text-align: center;
  margin: 0 12px;
}

.header-icon {
  font-size: 16px;
  color: #4b5565;
  width: 40px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 14px;
  background: #f0f4fa;
  cursor: pointer;
  transition: all 0.2s cubic-bezier(0.2, 0.9, 0.3, 1);
  box-shadow: 0 2px 6px rgba(0,0,0,0.02);
  -webkit-tap-highlight-color: transparent;
}

.header-icon:active {
  background: #e2e8f0;
  transform: scale(0.94);
  box-shadow: 0 4px 8px rgba(0,0,0,0.04);
}

.header-icon.disabled {
  opacity: 0.6;
  cursor: not-allowed;
  transform: none;
  box-shadow: none;
}

.loading-icon {
  display: inline-block;
  animation: spin 1.2s linear infinite;
  font-size: 18px;
  color: #2563eb;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}

/* 卡片样式 */
.card {
  background: #ffffff;
  border-radius: 16px;
  padding: 16px;
  margin-bottom: 16px;
  border: 1px solid #f0f4fa;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06);
  transition: all 0.2s ease;
}

.card:hover {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
}

.card:active {
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  transform: translateY(0);
}

/* 模态框字段 */
.modal-field {
  margin-bottom: 14px;
}

.modal-label {
  font-size: 13px;
  color: #64748b;
  margin-bottom: 6px;
  font-weight: 500;
  display: block;
}

.modal-input {
  width: 100%;
  padding: 12px 14px;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  font-size: 14px;
  background: #ffffff;
  transition: all 0.2s ease;
  -webkit-appearance: none;
  -moz-appearance: none;
  appearance: none;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
  box-shadow: inset 0 2px 4px rgba(0, 0, 0, 0.02);
  position: relative;
  z-index: 1;
}

.modal-input:focus {
  outline: none;
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px var(--color-primary-glow), inset 0 2px 4px rgba(0, 0, 0, 0.02);
  background: var(--color-bg-white);
  transform: translateY(-1px);
}

.input-error {
  border-color: var(--color-danger) !important;
  box-shadow: 0 0 0 3px rgba(229, 62, 62, 0.1) !important;
}

/* 日期输入框样式 */
input[type="date"] {
  background: #ffffff;
  padding-right: 14px;
}

/* iOS 日期输入框文字左对齐 */
input::-webkit-date-and-time-value {
  text-align: left;
}

/* 品种选择容器 */
.symbol-select-container {
  width: 100%;
  height: 140px;
  border: 1px solid #e2e8f0;
  border-radius: 10px;
  background: #ffffff;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
}

/* 品种选项 */
.symbol-option {
  display: flex;
  align-items: center;
  padding: 7px 14px;
  cursor: pointer;
  transition: all 0.15s ease;
  border-bottom: 1px solid #f8fafc;
}

.symbol-option:last-child {
  border-bottom: none;
}

.symbol-option:active {
  background-color: #f1f5f9;
}

.symbol-option-selected {
  background-color: #eff6ff;
}

.symbol-checkbox {
  width: 16px;
  height: 16px;
  margin-right: 10px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  border: 2px solid #cbd5e1;
  border-radius: 4px;
  background: #ffffff;
  transition: all 0.15s ease;
}

.symbol-option-selected .symbol-checkbox {
  background: var(--color-primary);
  border-color: var(--color-primary);
}

.symbol-checkbox::after {
  content: '';
  width: 5px;
  height: 9px;
  border: solid #ffffff;
  border-width: 0 2px 2px 0;
  transform: rotate(45deg) translate(-1px, -1px);
  opacity: 0;
  transition: opacity 0.15s ease;
}

.symbol-option-selected .symbol-checkbox::after {
  opacity: 1;
}

.symbol-label {
  font-size: 15px;
  color: #334155;
  font-weight: 500;
}

.modal-select:focus {
  outline: none;
  border-color: var(--color-primary);
  box-shadow: 0 0 0 3px var(--color-primary-glow), inset 0 2px 4px rgba(0, 0, 0, 0.02);
  background: var(--color-bg-white);
  transform: translateY(-1px);
}

/* 回测结果 */
#backtestProgress {
  text-align: center;
  padding: 16px;
  color: #2563eb;
  font-weight: 500;
  background: #f0f9ff;
  border-radius: 16px;
  margin-bottom: 16px;
  border: 1px solid #dbeafe;
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.1);
}

.backtest-result {
  background: #ffffff;
  border-radius: 16px;
  padding: 16px;
  margin-top: 16px;
  border: 1px solid #f0f4fa;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06);
  transition: all 0.2s ease;
}

.backtest-result:hover {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
}

.backtest-result:active {
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  transform: translateY(0);
}

.backtest-result a {
  color: white;
  text-decoration: none;
  font-weight: 600;
  transition: all 0.2s ease;
  display: block;
  text-align: center;
  padding: 12px;
  background: #2563eb;
  border-radius: 30px;
  margin-top: 12px;
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.2);
}

.backtest-result a:active {
  transform: scale(0.98);
  box-shadow: 0 2px 6px rgba(37, 99, 235, 0.3);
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

/* 页面布局 */
.page {
  min-height: 100%;
  padding: var(--space-lg);
  background: var(--color-bg);
  font-family: var(--font-family);
}

/* 覆盖全局媒体查询的底部间距，因为本页面没有底部导航栏 */
@media (max-width: 375px) {
  .page {
    padding-bottom: var(--space-sm);
  }
}

@media (min-width: 376px) and (max-width: 428px) {
  .page {
    padding-bottom: var(--space-md);
  }
}

@media (min-width: 429px) and (max-width: 768px) {
  .page {
    padding-bottom: var(--space-md);
  }
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .header {
    padding: 12px 16px;
    padding-top: calc(12px + env(safe-area-inset-top, 0px));
  }
  
  .header-title {
    font-size: 20px;
  }
  
  .header-icon {
    width: 44px;
    height: 44px;
  }
  
  .page {
    padding: 16px;
  }
  
  .card {
    padding: 16px;
    margin-bottom: 12px;
  }
  
  .modal-field {
    margin-bottom: 14px;
  }
  
  .modal-input {
    padding: 12px 14px;
  }
  
  .symbol-select-container {
    height: 120px;
  }
  
  #backtestProgress {
    padding: 16px;
    margin-bottom: 12px;
  }
  
  .backtest-result {
    padding: 16px;
    margin-top: 12px;
  }
  
  .backtest-result a {
    padding: 12px;
    margin-top: 10px;
  }
  
  .symbol-option {
    padding: 8px 12px;
  }
  
  .symbol-label {
    font-size: 14px;
  }
}
</style>
