<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { showToast, showConfirmDialog } from 'vant'
import { useStrategyStore } from '../stores/strategy'
import type { SymbolConfig } from '../api/strategy'
import { putStrategies } from '../api/strategy'
import PasswordConfirmDialog from '../components/PasswordConfirmDialog.vue'

const router = useRouter()
const strategyStore = useStrategyStore()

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

onMounted(() => {
  strategyStore.fetchConfig()
})

function step(value: number, delta: number, min: number, max: number) {
  const v = value + delta
  return Math.min(max, Math.max(min, Math.round(v * 10) / 10))
}

function inc(symbol: SymbolConfig, key: 'liquidity' | 'trend' | 'volatility') {
  strategyStore.updateSymbol(
    strategyStore.config.symbols.indexOf(symbol),
    { [key]: step(symbol[key], 0.1, 0.1, 2.0) }
  )
}

function dec(symbol: SymbolConfig, key: 'liquidity' | 'trend' | 'volatility') {
  strategyStore.updateSymbol(
    strategyStore.config.symbols.indexOf(symbol),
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
  strategyStore.addSymbol({
    code: s.code.trim(),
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
        symbols: strategyStore.config.symbols,
        risk: strategyStore.config.risk,
      },
      pwd
    )
    if (data.code === 0) {
      showToast('操作成功')
      router.replace('/home')
    } else {
      showToast(data.msg || '保存失败')
    }
  } catch {
    showToast('请求失败')
  }
}

function save() {
  showPassword.value = true
}
</script>

<template>
  <div class="page">
    <div class="header">
      <span class="header-icon" @click="router.replace('/home')">←</span>
      <span class="header-title">品种配置</span>
      <span class="header-icon" @click="save" data-tooltip="保存配置">💾</span>
    </div>

    <div v-for="(sym, i) in strategyStore.config.symbols" :key="i" class="symbol-card">
      <div class="card-header">
        <span class="market-badge" :class="{ disabled: sym.market === 'stock' }">{{ sym.market === 'stock' ? '股票' : '期货' }}</span>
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
            @mousedown="startParamRepeat(sym, 'liquidity', -0.1)"
            @mouseup="stopParamRepeat"
            @mouseleave="stopParamRepeat"
            @touchstart.prevent="startParamRepeat(sym, 'liquidity', -0.1)"
            @touchend="stopParamRepeat"
            @touchcancel="stopParamRepeat"
          >−</button>
          <span>{{ sym.liquidity }}</span>
          <button
            type="button"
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
            @mousedown="startParamRepeat(sym, 'trend', -0.1)"
            @mouseup="stopParamRepeat"
            @mouseleave="stopParamRepeat"
            @touchstart.prevent="startParamRepeat(sym, 'trend', -0.1)"
            @touchend="stopParamRepeat"
            @touchcancel="stopParamRepeat"
          >−</button>
          <span>{{ sym.trend }}</span>
          <button
            type="button"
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
            @mousedown="startParamRepeat(sym, 'volatility', -0.1)"
            @mouseup="stopParamRepeat"
            @mouseleave="stopParamRepeat"
            @touchstart.prevent="startParamRepeat(sym, 'volatility', -0.1)"
            @touchend="stopParamRepeat"
            @touchcancel="stopParamRepeat"
          >−</button>
          <span>{{ sym.volatility }}</span>
          <button
            type="button"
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
        />
      </div>
    </div>

    <button class="btn-secondary" @click="openAdd">+ 添加品种</button>

    <div class="card">
      <div style="font-weight:600; color:#0f172a; margin-bottom:16px;">⚡ 风控设置</div>
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:14px;">
        <span style="color:#64748b;">单品种最大持仓</span>
        <input
          v-model.number="strategyStore.config.risk.max_position_per_symbol"
          type="number"
          min="1"
          max="100"
          style="width:90px; padding:8px; border:1px solid #e2e8f0; border-radius:12px; text-align:center; background:white;"
        />
      </div>
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <span style="color:#64748b;">每日亏损限额</span>
        <input
          v-model.number="strategyStore.config.risk.daily_loss_limit"
          type="number"
          min="0"
          step="100"
          style="width:100px; padding:8px; border:1px solid #e2e8f0; border-radius:12px; text-align:center; background:white;"
        />
      </div>
    </div>

    <PasswordConfirmDialog
      :show="showPassword"
      title="输入密码保存配置"
      @confirm="onPasswordConfirm"
      @cancel="showPassword = false"
    />

    <van-popup v-model:show="showAddModal" position="bottom" round>
      <div class="modal">
        <div class="modal-title">添加品种</div>
        <div class="modal-field">
          <div class="modal-label">市场</div>
          <select v-model="newSymbol.market" class="modal-select">
            <option value="future">期货</option>
            <option value="stock" disabled>股票（暂缓）</option>
          </select>
        </div>
        <div class="modal-field">
          <div class="modal-label">代码</div>
          <input v-model="newSymbol.code" type="text" class="modal-input" placeholder="例如 rb2505" />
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
.market-badge.disabled {
  color: #94a3b8;
  opacity: 0.7;
}
</style>
