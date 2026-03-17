<script setup lang="ts">
import { ref, onMounted, inject, watch, computed, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { showToast, showConfirmDialog } from 'vant'
import { useStrategyStore } from '../stores/strategy'
import type { SymbolConfig } from '../api/strategy'
import { putStrategies } from '../api/strategy'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'

const router = useRouter()
const strategyStore = useStrategyStore()
const modal = inject('modal')

const showPassword = ref(false)
const showAddModal = ref(false)
const newSymbol = ref<Partial<SymbolConfig>>({
  code: '',
  market: 'future',
  liquidity: 1.0,
  trend: 1.0,
  volatility: 1.0,
  enabled: true,
})

// 缓存策略配置，避免重复计算
const symbols = computed(() => strategyStore.config.symbols)
const riskConfig = computed(() => strategyStore.config.risk)

onMounted(() => {
  strategyStore.fetchConfig()
})

// 清理定时器
onUnmounted(() => {
  stopParamRepeat()
})

function step(value: number, delta: number, min: number, max: number) {
  const v = value + delta
  return Math.min(max, Math.max(min, Math.round(v * 10) / 10))
}

function inc(symbol: SymbolConfig, key: 'liquidity' | 'trend' | 'volatility') {
  const index = symbols.value.indexOf(symbol)
  if (index === -1) return
  
  strategyStore.updateSymbol(
    index,
    { [key]: step(symbol[key], 0.1, 0.1, 2.0) }
  )
}

function dec(symbol: SymbolConfig, key: 'liquidity' | 'trend' | 'volatility') {
  const index = symbols.value.indexOf(symbol)
  if (index === -1) return
  
  strategyStore.updateSymbol(
    index,
    { [key]: step(symbol[key], -0.1, 0.1, 2.0) }
  )
}

let paramTimer: ReturnType<typeof setInterval> | null = null

function startParamRepeat(
  symbol: SymbolConfig,
  key: 'liquidity' | 'trend' | 'volatility',
  delta: number
) {
  const fn = delta > 0 ? inc : dec
  fn(symbol, key)
  paramTimer = setInterval(() => fn(symbol, key), 200)
}

function stopParamRepeat() {
  if (paramTimer) {
    clearInterval(paramTimer)
    paramTimer = null
  }
}

function remove(i: number) {
  showConfirmDialog({
    title: '确认删除',
    message: '确定删除该品种？',
  })
    .then(() => {
      strategyStore.removeSymbol(i)
      showToast('已删除')
    })
    .catch(() => {})
}

function openAdd() {
  newSymbol.value = {
    code: '',
    market: 'future',
    liquidity: 1.0,
    trend: 1.0,
    volatility: 1.0,
    enabled: true,
  }
  showAddModal.value = true
}

function confirmAdd() {
  const s = newSymbol.value
  if (!s.code?.trim()) {
    showToast('请输入品种代码')
    return
  }
  
  let code = s.code.trim()
  // 自动处理股票代码后缀
  if (s.market === 'stock' && !code.includes('.')) {
    // 6开头的股票默认为上海交易所
    if (code.startsWith('6')) {
      code += '.SH'
    } else {
      // 其他开头的股票默认为深圳交易所
      code += '.SZ'
    }
  }
  
  strategyStore.addSymbol({
    code: code,
    market: s.market || 'future',
    liquidity: s.liquidity ?? 1.0,
    trend: s.trend ?? 1.0,
    volatility: s.volatility ?? 1.0,
    enabled: s.enabled ?? true,
  })
  showAddModal.value = false
  showToast('添加成功')
}

async function onPasswordConfirm(pwd: string) {
  showPassword.value = false
  try {
    const { data } = await putStrategies(
      {
        symbols: symbols.value,
        risk: riskConfig.value,
      },
      pwd
    )
    if (data.code === 0) {
      showToast('操作成功')
      router.replace('/home')
    } else {
      showToast(data.msg || '保存失败')
    }
  } catch (error) {
    console.error('保存配置失败:', error)
    showToast('请求失败')
  }
}

function save() {
  showPassword.value = true
}

// 监听弹窗显示状态
watch([showPassword, showAddModal], (values) => {
  const anyModalVisible = values.some(v => v)
  if (anyModalVisible) {
    modal?.show()
  } else {
    modal?.hide()
  }
})
</script>

<template>
  <div class="page">
    <div class="header">
      <span class="header-icon" @click="router.replace('/home')">←</span>
      <span class="header-title">品种配置</span>
      <span class="header-icon" @click="save" data-tooltip="保存配置">💾</span>
    </div>

    <div v-for="(sym, i) in symbols" :key="i" class="symbol-card">
      <div class="card-header">
        <span class="market-badge">{{ sym.market === 'stock' ? '股票' : '期货' }}</span>
        <span class="delete-icon" @click="() => remove(i)">🗑️</span>
      </div>
      <div class="code-row">
        <span class="code-label">代码</span>
        <span class="code-value">{{ sym.code }}</span>
      </div>
      <div class="param-row">
        <span class="param-label">流动</span>
        <div class="param-control">
          <button
            type="button"
            class="param-btn"
            @mousedown="startParamRepeat(sym, 'liquidity', -0.1)"
            @mouseup="stopParamRepeat"
            @mouseleave="stopParamRepeat"
            @touchstart.prevent="startParamRepeat(sym, 'liquidity', -0.1)"
            @touchend="stopParamRepeat"
            @touchcancel="stopParamRepeat"
          >−</button>
          <span class="param-value">{{ sym.liquidity }}</span>
          <button
            type="button"
            class="param-btn"
            @mousedown="startParamRepeat(sym, 'liquidity', 0.1)"
            @mouseup="stopParamRepeat"
            @mouseleave="stopParamRepeat"
            @touchstart.prevent="startParamRepeat(sym, 'liquidity', 0.1)"
            @touchend="stopParamRepeat"
            @touchcancel="stopParamRepeat"
          >+</button>
        </div>
      </div>
      <div class="param-row">
        <span class="param-label">趋势</span>
        <div class="param-control">
          <button
            type="button"
            class="param-btn"
            @mousedown="startParamRepeat(sym, 'trend', -0.1)"
            @mouseup="stopParamRepeat"
            @mouseleave="stopParamRepeat"
            @touchstart.prevent="startParamRepeat(sym, 'trend', -0.1)"
            @touchend="stopParamRepeat"
            @touchcancel="stopParamRepeat"
          >−</button>
          <span class="param-value">{{ sym.trend }}</span>
          <button
            type="button"
            class="param-btn"
            @mousedown="startParamRepeat(sym, 'trend', 0.1)"
            @mouseup="stopParamRepeat"
            @mouseleave="stopParamRepeat"
            @touchstart.prevent="startParamRepeat(sym, 'trend', 0.1)"
            @touchend="stopParamRepeat"
            @touchcancel="stopParamRepeat"
          >+</button>
        </div>
      </div>
      <div class="param-row">
        <span class="param-label">波动</span>
        <div class="param-control">
          <button
            type="button"
            class="param-btn"
            @mousedown="startParamRepeat(sym, 'volatility', -0.1)"
            @mouseup="stopParamRepeat"
            @mouseleave="stopParamRepeat"
            @touchstart.prevent="startParamRepeat(sym, 'volatility', -0.1)"
            @touchend="stopParamRepeat"
            @touchcancel="stopParamRepeat"
          >−</button>
          <span class="param-value">{{ sym.volatility }}</span>
          <button
            type="button"
            class="param-btn"
            @mousedown="startParamRepeat(sym, 'volatility', 0.1)"
            @mouseup="stopParamRepeat"
            @mouseleave="stopParamRepeat"
            @touchstart.prevent="startParamRepeat(sym, 'volatility', 0.1)"
            @touchend="stopParamRepeat"
            @touchcancel="stopParamRepeat"
          >+</button>
        </div>
      </div>
      <div class="switch-row">
        <span class="switch-label">启用</span>
        <van-switch
          :model-value="sym.enabled"
          @update:model-value="(v: boolean) => strategyStore.updateSymbol(i, { enabled: v })"
          size="24"
        />
      </div>
    </div>

    <button class="btn-secondary" @click="openAdd">+ 添加品种</button>

    <div class="card risk-card">
      <div class="risk-header">⚡ 风控设置</div>
      <div class="risk-row">
        <span class="risk-label">单品种最大持仓</span>
        <input
          v-model.number="riskConfig.max_position_per_symbol"
          type="number"
          min="1"
          max="100"
          class="risk-input"
        />
      </div>
      <div class="risk-row">
        <span class="risk-label">每日亏损限额</span>
        <input
          v-model.number="riskConfig.daily_loss_limit"
          type="number"
          min="0"
          step="100"
          class="risk-input"
        />
      </div>
    </div>

    <PasswordConfirmDialog
      :show="showPassword"
      title="输入密码保存配置"
      @confirm="onPasswordConfirm"
      @cancel="showPassword = false"
    />

    <van-popup v-model:show="showAddModal" position="bottom" round :lock-scroll="true">
      <div class="modal">
        <div class="modal-title">添加品种</div>
        <div class="modal-field">
          <div class="modal-label">市场</div>
          <select v-model="newSymbol.market" class="modal-input">
            <option value="stock">股票</option>
            <option value="future">期货</option>
          </select>
        </div>
        <div class="modal-field">
          <div class="modal-label">代码</div>
          <input v-model="newSymbol.code" type="text" class="modal-input" :placeholder="newSymbol.market === 'stock' ? '例如 600000' : '例如 rb2505'" />
        </div>
        <div class="modal-field">
          <div class="modal-label">流动性系数</div>
          <input v-model.number="newSymbol.liquidity" type="number" class="modal-input" step="0.1" min="0.1" max="2.0" />
        </div>
        <div class="modal-field">
          <div class="modal-label">趋势性系数</div>
          <input v-model.number="newSymbol.trend" type="number" class="modal-input" step="0.1" min="0.1" max="2.0" />
        </div>
        <div class="modal-field">
          <div class="modal-label">波动性系数</div>
          <input v-model.number="newSymbol.volatility" type="number" class="modal-input" step="0.1" min="0.1" max="2.0" />
        </div>
        <div class="modal-buttons">
          <div class="modal-btn cancel" @click="showAddModal = false">取消</div>
          <div class="modal-btn confirm" @click="confirmAdd">确认添加</div>
        </div>
      </div>
    </van-popup>
  </div>
</template>

<style scoped>
/* 头部样式 */
.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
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
  font-size: 24px;
  font-weight: 600;
  color: #0f172a;
  letter-spacing: -0.3px;
}

.header-icon {
  font-size: 20px;
  color: #64748b;
  width: 40px;
  height: 40px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
  background: #f1f5f9;
  cursor: pointer;
  transition: background 0.2s, transform 0.1s;
  -webkit-tap-highlight-color: transparent;
}

.header-icon:active {
  background: #e2e8f0;
  transform: scale(0.96);
}

/* 删除图标 */
.delete-icon {
  color: #ef4444;
  font-size: 20px;
  padding: 6px;
  border-radius: 50%;
  cursor: pointer;
  transition: all 0.2s;
  -webkit-tap-highlight-color: transparent;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 32px;
  height: 32px;
}

.delete-icon:active {
  background: #fee2e2;
  transform: scale(0.9);
}

/* 品种卡片 */
.symbol-card {
  background: #ffffff;
  border-radius: 20px;
  padding: 18px;
  margin-bottom: 16px;
  border: 1px solid #f1f5f9;
  box-shadow: 0 2px 8px rgba(0,0,0,0.02);
  transition: box-shadow 0.2s;
}

.symbol-card:hover {
  box-shadow: 0 8px 20px rgba(0,0,0,0.05);
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.market-badge {
  padding: 4px 12px;
  border-radius: 30px;
  font-size: 12px;
  font-weight: 500;
  background: #f1f5f9;
  color: #334155;
  transition: all 0.2s;
}



/* 代码行 */
.code-row {
  display: flex;
  align-items: center;
  margin-bottom: 16px;
}

.code-label {
  width: 50px;
  font-size: 14px;
  color: #64748b;
}

.code-value {
  font-weight: 600;
  font-size: 18px;
  color: #0f172a;
  flex: 1;
}

/* 参数行 */
.param-row {
  display: flex;
  align-items: center;
  margin-bottom: 12px;
}

.param-label {
  width: 50px;
  font-size: 14px;
  color: #64748b;
}

.param-control {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #f8fafc;
  border-radius: 30px;
  padding: 4px;
  border: 1px solid #e2e8f0;
  transition: all 0.2s;
}

.param-control:focus-within {
  border-color: #2563eb;
  box-shadow: 0 0 0 3px rgba(37,99,235,0.1);
}

.param-btn {
  width: 34px;
  height: 34px;
  border: none;
  background: white;
  border-radius: 50%;
  font-size: 16px;
  font-weight: 600;
  color: #2563eb;
  cursor: pointer;
  box-shadow: 0 2px 6px rgba(0,0,0,0.02);
  transition: background 0.2s;
  -webkit-tap-highlight-color: transparent;
  -webkit-appearance: none;
  appearance: none;
  display: flex;
  align-items: center;
  justify-content: center;
}

.param-btn:active {
  background: #f1f5f9;
}

.param-value {
  font-weight: 600;
  min-width: 40px;
  text-align: center;
  color: #0f172a;
}

/* 开关行 */
.switch-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding-top: 16px;
  border-top: 1px solid #f1f5f9;
}

.switch-label {
  font-weight: 600;
  color: #0f172a;
  font-size: 16px;
}

/* 添加按钮 */
.btn-secondary {
  background: #f1f5f9;
  color: #2563eb;
  padding: 14px;
  border-radius: 30px;
  text-align: center;
  font-weight: 500;
  cursor: pointer;
  border: 1px solid #e2e8f0;
  transition: background 0.2s;
  width: 100%;
  margin: 16px 0;
}

.btn-secondary:active {
  background: #e2e8f0;
}

/* 风控设置 */
.risk-card {
  background: #ffffff;
  border-radius: 20px;
  padding: 18px;
  margin-bottom: 16px;
  border: 1px solid #f0f0f0;
}

.risk-header {
  font-weight: 600;
  color: #0f172a;
  margin-bottom: 16px;
  font-size: 16px;
  display: flex;
  align-items: center;
  gap: 6px;
}

.risk-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 14px;
}

.risk-row:last-child {
  margin-bottom: 0;
}

.risk-label {
  color: #64748b;
  font-weight: 500;
  font-size: 14px;
}

.risk-input {
  width: 90px;
  padding: 10px 12px;
  border: 1px solid #e2e8f0;
  border-radius: 14px;
  text-align: center;
  background: #f8fafc;
  font-size: 15px;
  color: #0f172a;
  transition: all 0.2s;
  -webkit-appearance: none;
  -moz-appearance: none;
  appearance: none;
}

.risk-input:focus {
  outline: none;
  border-color: #2563eb;
  box-shadow: 0 0 0 3px rgba(37,99,235,0.1);
  background: white;
}

/* 模态框样式已移至 design-tokens.css */

select.modal-input {
  appearance: none;
  -webkit-appearance: none;
  -moz-appearance: none;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='%2364748b' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 12px center;
  padding-right: 36px;
}

/* 覆盖 van-popup 样式 */
:deep(.van-popup) {
  z-index: 2000;
}

/* Safari specific styles */
@media screen and (-webkit-min-device-pixel-ratio: 0) {
  /* Fix input fields on Safari */
  input[type="number"] {
    -webkit-appearance: textfield;
  }
  
  input[type="number"]::-webkit-inner-spin-button,
  input[type="number"]::-webkit-outer-spin-button {
    -webkit-appearance: none;
    margin: 0;
  }
  
  /* Improve button tap area */
  .param-btn {
    -webkit-tap-highlight-color: transparent;
  }
  
  /* Improve scroll performance */
  .content-wrapper {
    -webkit-overflow-scrolling: touch;
  }
  
  /* Fix modal animation */
  .van-popup {
    -webkit-backdrop-filter: blur(12px);
    backdrop-filter: blur(12px);
  }
  
  /* Improve text rendering */
  .header-title,
  .code-value,
  .param-value,
  .modal-title,
  .risk-header {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
  }
  
  /* Fix select dropdown */
  select {
    -webkit-appearance: none;
  }
  
  /* Fix switch styling */
  .van-switch {
    --van-switch-size: 24px;
  }
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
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
  
  .symbol-card {
    padding: 18px;
    margin-bottom: 16px;
  }
  
  .code-row {
    margin-bottom: 16px;
    padding-bottom: 12px;
  }
  
  .code-value {
    font-size: 18px;
  }
  
  .param-row {
    margin-bottom: 14px;
  }
  
  .param-control {
    padding: 4px;
  }
  
  .param-btn {
    width: 34px;
    height: 34px;
    font-size: 16px;
  }
  
  .param-value {
    min-width: 44px;
    font-size: 15px;
  }
  
  .switch-row {
    padding-top: 14px;
  }
  
  .btn-secondary {
    padding: 14px;
    margin: 16px 0;
  }
  
  .risk-card {
    padding: 18px;
    margin-bottom: 16px;
  }
  
  .risk-header {
    font-size: 16px;
    margin-bottom: 16px;
  }
  
  .risk-row {
    margin-bottom: 14px;
  }
  
  .risk-input {
    padding: 8px 10px;
    font-size: 15px;
  }
  
  .modal {
    padding: 24px 20px 48px;
    padding-bottom: calc(24px + env(safe-area-inset-bottom, 24px));
  }
  
  .modal-title {
    font-size: 20px;
    margin-bottom: 20px;
  }
  
  .modal-field {
    margin-bottom: 16px;
  }
  
  .modal-input {
    padding: 14px 16px;
  }
  
  .modal-buttons {
    margin-top: 24px;
    gap: 12px;
  }
  
  .modal-btn {
    padding: 14px;
  }
}
</style>
