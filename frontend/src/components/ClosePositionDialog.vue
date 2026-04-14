<script setup lang="ts">
import { ref, watch, computed, inject, onMounted, nextTick } from 'vue'
import { Popup, showToast } from 'vant'
import { useKeyboard } from '../composables/useKeyboard'

interface Position {
  symbol: string
  direction: string
  volume: number
  entry_price: number
  current_price: number
  unrealized_pnl: number
  pnl_percent: number
  fee: number
  hold_time?: string
  mode?: string
  order_id?: string
}

const props = defineProps<{
  show: boolean
  position: Position | null
}>()

const emit = defineEmits(['update:show', 'confirm', 'cancel'])

const closeQty = ref(1)
const selectedDirection = ref('long')
const modal = inject('modal') as any
const { isKeyboardActive, keyboardHeight, isLandscape, collectInputElements } = useKeyboard()

// 计算弹出框的样式
const popupStyle = computed(() => {
  if (isKeyboardActive.value) {
    // 键盘弹出时，调整弹出框的底部位置
    return {
      transform: `translateY(-${keyboardHeight.value}px)`
    }
  }
  return {
    transform: 'translateY(0)'
  }
})

// 计算对话框的样式
const dialogStyle = computed(() => {
  const style: Record<string, string> = {}
  
  if (isKeyboardActive.value) {
    // 键盘弹出时，调整对话框的最大高度和内边距
    // iPhone13横屏模式下键盘占用更多空间，需要更小的maxHeight
    style.maxHeight = isLandscape.value ? '50vh' : '70vh'
    style.paddingBottom = isLandscape.value ? '16px' : '24px'
  } else {
    // 键盘收起时，恢复默认样式
    style.maxHeight = isLandscape.value ? '75vh' : '85vh'
    style.paddingBottom = '20px'
  }
  
  return style
})

// 当弹窗打开且有持仓数据时，默认填入全部手数
watch(() => props.show, (newVal) => {
  if (newVal) {
    modal?.show()
    if (props.position) {
      closeQty.value = props.position.volume
      selectedDirection.value = props.position.direction
    }
    // 延迟聚焦，确保弹窗已完全显示
    setTimeout(() => {
      const input = document.querySelector('.qty-input')
      input?.focus()
    }, 300)
  } else {
    modal?.hide()
  }
})

// 监听键盘状态变化，确保输入框在可视区域内
watch(isKeyboardActive, (value) => {
  if (value) {
    setTimeout(() => {
      const input = document.querySelector('.qty-input')
      if (input) {
        input.focus()
      }
    }, 200)
  }
})

const isLong = computed(() => props.position?.direction === 'long')
const pnlIsPositive = computed(() => {
  const pnl = props.position?.unrealized_pnl ?? 0
  return pnl > 0
})

const pnlIsNegative = computed(() => {
  const pnl = props.position?.unrealized_pnl ?? 0
  return pnl < 0
})

const pnlIsNeutral = computed(() => {
  const pnl = props.position?.unrealized_pnl ?? 0
  return pnl === 0
})

const pnlClass = computed(() => {
  if (pnlIsPositive.value) return 'profit-positive'
  if (pnlIsNegative.value) return 'profit-negative'
  return 'profit-neutral'
})

function handleMinus() {
  if (closeQty.value > 1) {
    closeQty.value--
  }
}

function handlePlus() {
  if (props.position && closeQty.value < props.position.volume) {
    closeQty.value++
  }
}

function handleInput(e: Event) {
  const target = e.target as HTMLInputElement
  let val = parseInt(target.value)
  if (isNaN(val)) val = 1
  if (val < 1) val = 1
  if (props.position && val > props.position.volume) val = props.position.volume
  closeQty.value = val
}

function onCancel() {
  emit('update:show', false)
  emit('cancel')
}

function onConfirm() {
  if (!props.position) return
  if (closeQty.value < 1 || closeQty.value > props.position.volume) {
    showToast(`请输入 1-${props.position.volume} 之间的有效手数`)
    return
  }
  emit('confirm', {
    volume: closeQty.value,
    direction: selectedDirection.value,
    order_id: props.position.order_id
  })
}

function formatCurrency(val: number) {
  return `¥${val.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

function formatPnl(val: number, percent: number) {
  const sign = val > 0 ? '+' : ''
  const pPercent = percent > 0 ? '+' : ''
  return `${sign}${formatCurrency(val)} (${pPercent}${percent.toFixed(2)}%)`
}

onMounted(() => {
  // 收集输入框元素，以便监听聚焦事件
  nextTick(() => {
    const modalElement = document.querySelector('.close-position-modal-sheet')
    if (modalElement) {
      collectInputElements(modalElement as HTMLElement)
    }
  })
})
</script>

<template>
  <Popup
    :show="props.show"
    @update:show="emit('update:show', $event)"
    position="bottom"
    round
    teleport="body"
    class="close-position-popup"
    :overlay-style="{ backgroundColor: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(8px)', WebkitBackdropFilter: 'blur(8px)' }"
    :z-index="3000"
    :style="popupStyle"
  >
    <div class="modal-sheet close-position-modal-sheet" v-if="props.position" :style="dialogStyle">
      <div class="modal-header">
        <div class="title-section">
          <span class="modal-symbol">{{ props.position.symbol }}</span>
          <span :class="['modal-direction', isLong ? 'long' : 'short']">
            {{ isLong ? '多' : '空' }}
          </span>
        </div>
        <button class="close-btn" @click="onCancel">✕</button>
      </div>

      <!-- 持仓详情 -->
      <div class="detail-card">
        <div class="info-row">
          <span class="info-label">开仓均价</span>
          <span class="info-value">{{ formatCurrency(props.position.entry_price) }}</span>
        </div>
        <div class="info-row">
          <span class="info-label">最新价</span>
          <span class="info-value">{{ formatCurrency(props.position.current_price) }}</span>
        </div>
        <div class="info-row">
          <span class="info-label">浮动盈亏</span>
          <span :class="['info-value', 'profit-value', pnlClass]">
            {{ formatPnl(props.position.unrealized_pnl, props.position.pnl_percent) }}
          </span>
        </div>
        <div class="info-row">
          <span class="info-label">手续费</span>
          <span class="info-value">{{ formatCurrency(props.position.fee) }}</span>
        </div>
        <div class="info-row" v-if="props.position.order_id">
          <span class="info-label">订单ID</span>
          <span class="info-value">{{ props.position.order_id }}</span>
        </div>
      </div>

      <!-- 平仓方向 -->
      <div class="direction-section">
        <div class="direction-header">
          <span>平仓方向</span>
        </div>
        <div class="direction-options">
          <button 
            :class="['direction-btn', selectedDirection === 'long' ? 'active' : '']" 
            @click="selectedDirection = 'long'"
          >
            平多仓
          </button>
          <button 
            :class="['direction-btn', selectedDirection === 'short' ? 'active' : '']" 
            @click="selectedDirection = 'short'"
          >
            平空仓
          </button>
        </div>
      </div>

      <!-- 平仓数量 -->
      <div class="qty-section">
        <div class="qty-header">
          <span>平仓数量</span>
          <span class="max-tag">可平 {{ props.position.volume }} 手</span>
        </div>
        <div class="stepper">
          <button 
            :class="['step-btn', closeQty <= 1 ? 'disabled' : '']" 
            @click="handleMinus"
          >−</button>
          <input 
            type="number" 
            class="qty-input" 
            :value="closeQty"
            @input="handleInput"
          >
          <button 
            :class="['step-btn', closeQty >= props.position.volume ? 'disabled' : '']" 
            @click="handlePlus"
          >+</button>
        </div>
      </div>

      <div class="action-buttons">
        <button class="btn-cancel" @click="onCancel">取消</button>
        <button class="btn-next" @click="onConfirm">下一步</button>
      </div>
    </div>
  </Popup>
</template>

<style scoped>
.close-position-popup {
  background: transparent !important;
}

.modal-sheet {
  background: #FFFFFF;
  width: 100%;
  border-radius: 20px 20px 0 0;
  padding: 16px 16px 20px;
  box-shadow: 0 -4px 12px rgba(0, 0, 0, 0.04);
  border-top: 1px solid #edf2f7;
  max-height: 85vh;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  box-sizing: border-box;
  animation: slideUp 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
}

.modal-sheet-leave {
  animation: slideDown 0.2s cubic-bezier(0.4, 0, 0.2, 1);
}

@keyframes slideUp {
  from {
    opacity: 0;
    transform: translateY(30px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@keyframes slideDown {
  from {
    opacity: 1;
    transform: translateY(0);
  }
  to {
    opacity: 0;
    transform: translateY(30px);
  }
}

/* 头部 */
.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.title-section {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: center;
}

.modal-symbol {
  font-size: 17px;
  font-weight: 700;
  color: #1e2f3e;
  letter-spacing: -0.3px;
}

/* 方向标签：多单绿色，空单红色（与首页保持一致） */
.modal-direction {
  font-size: 12px;
  font-weight: 600;
  padding: 2px 10px;
  border-radius: 20px;
}
.modal-direction.long {
  background: #ffeaea;
  color: #e85d5d;
}
.modal-direction.short {
  background: #e6f7ec;
  color: #2e7d32;
}

.close-btn {
  background: #f0f2f5;
  border: none;
  width: 40px;
  height: 40px;
  border-radius: 50%;
  font-size: 18px;
  color: #5a6e8a;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  -webkit-tap-highlight-color: transparent;
  touch-action: manipulation;
  user-select: none;
}
.close-btn:active {
  background: #e4e6ea;
  transform: scale(0.94);
}

/* 确保在移动设备上有足够的点击区域 */
@media (hover: none) and (pointer: coarse) {
  .close-btn {
    width: 44px;
    height: 44px;
  }
  
  /* 方向选择按钮 */
  .direction-btn {
    padding: 12px;
    font-size: 14px;
  }
  
  /* 数量调节按钮 */
  .step-btn {
    width: 40px;
    height: 40px;
  }
  
  /* 数量输入框 */
  .qty-input {
    font-size: 20px;
  }
  
  /* 操作按钮 */
  .btn-next, .btn-cancel {
    padding: 14px;
    font-size: 16px;
  }
}

/* 小屏幕设备优化 */
@media (max-width: 375px) {
  /* 模态框内边距 */
  .modal-sheet {
    padding: 12px 12px 16px;
  }
  
  /* 持仓详情卡片 */
  .detail-card {
    padding: 8px 8px;
    margin-bottom: 10px;
  }
  
  /* 信息行 */
  .info-row {
    margin-bottom: 8px;
    font-size: 12px;
  }
  
  /* 信息值 */
  .info-value {
    font-size: 13px;
  }
  
  /* 方向选择区 */
  .direction-section {
    margin-bottom: 12px;
  }
  
  /* 数量调节区 */
  .qty-section {
    margin-bottom: 12px;
  }
  
  /* 方向按钮 */
  .direction-btn {
    padding: 8px;
    font-size: 12px;
  }
  
  /* 数量输入框 */
  .qty-input {
    font-size: 16px;
  }
}

/* 横屏模式优化 */
@media (orientation: landscape) {
  /* 模态框最大高度 */
  .modal-sheet {
    max-height: 70vh;
  }
  
  /* 持仓详情卡片 */
  .detail-card {
    padding: 12px 12px;
  }
  
  /* 信息行 */
  .info-row {
    margin-bottom: 8px;
  }
  
  /* 方向选择和数量调节区 */
  .direction-section,
  .qty-section {
    margin-bottom: 12px;
  }
}

/* 持仓详情卡片 */
.detail-card {
  background: #fafcff;
  border-radius: 14px;
  padding: 10px 10px;
  margin-bottom: 12px;
  border: 1px solid #edf2f7;
}

.info-row {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 10px;
  font-size: 13px;
}
.info-row:last-child {
  margin-bottom: 0;
}

.info-label {
  color: #7c8ba0;
  font-size: 13px;
}
.info-value {
  font-weight: 600;
  color: #1e2f3e;
  font-size: 14px;
}
.profit-value {
  font-weight: 700;
}
/* 红涨绿跌 */
.profit-positive {
  color: var(--color-danger);
}
.profit-negative {
  color: var(--color-success);
}
.profit-neutral {
  color: var(--color-text-secondary);
}

/* 方向选择区 */
.direction-section {
  margin-bottom: 16px;
}

.direction-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 8px;
  font-size: 13px;
  font-weight: 600;
  color: #1e2f3e;
}

.direction-options {
  display: flex;
  gap: 8px;
}

.direction-btn {
  flex: 1;
  padding: 10px;
  background: #fafcff;
  border: 1px solid #ecf3fa;
  border-radius: 14px;
  font-size: 13px;
  font-weight: 600;
  color: #1e2f3e;
  cursor: pointer;
  transition: all 0.2s ease;
}

.direction-btn:hover {
  background: #ecf3fa;
}

.direction-btn.active {
  background: linear-gradient(145deg, #ef4444, #b91c1c);
  color: white;
  border-color: #ef4444;
  box-shadow: 0 4px 12px -6px #b91c1c;
}

.direction-btn:active {
  transform: scale(0.97);
}

/* 数量调节区 */
.qty-section {
  margin-bottom: 16px;
}

.qty-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 8px;
  font-size: 13px;
  font-weight: 600;
  color: #1e2f3e;
}

.max-tag {
  background: #f0f4fa;
  padding: 3px 10px;
  border-radius: 24px;
  font-size: 12px;
  color: #e85d5d;
  font-weight: 500;
}

.stepper {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #fafcff;
  border-radius: 14px;
  padding: 8px;
  border: 1px solid #ecf3fa;
}

.step-btn {
  width: 36px;
  height: 36px;
  background: transparent;
  border: none;
  font-size: 18px;
  font-weight: 600;
  color: #e85d5d;
  cursor: pointer;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  -webkit-tap-highlight-color: transparent;
}
.step-btn:active {
  background: #ecf3fa;
}
.step-btn.disabled {
  opacity: 0.3;
  pointer-events: none;
}

.qty-input {
  flex: 1;
  text-align: center;
  font-size: 18px;
  font-weight: 700;
  background: transparent;
  border: none;
  color: #1e2f3e;
  font-family: monospace;
}
.qty-input:focus {
  outline: none;
}

/* 按钮组 */
.action-buttons {
  display: flex;
  gap: 8px;
}

.btn-cancel {
  flex: 0.6;
  background: #f0f2f5;
  border: none;
  border-radius: 32px;
  padding: 10px 0;
  font-size: 12px;
  font-weight: 600;
  color: #64748b;
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
}
.btn-cancel:active {
  background: #e4e6ea;
  transform: scale(0.97);
}

.btn-next {
  flex: 1;
  background: linear-gradient(145deg, #ef4444, #b91c1c);
  border: none;
  border-radius: 32px;
  padding: 10px 0;
  font-size: 13px;
  font-weight: 700;
  color: white;
  cursor: pointer;
  box-shadow: 0 4px 12px -6px #b91c1c;
  -webkit-tap-highlight-color: transparent;
}
.btn-next:active {
  transform: scale(0.97);
  background: linear-gradient(145deg, #b91c1c, #991b1b);
}

input[type=number]::-webkit-inner-spin-button,
input[type=number]::-webkit-outer-spin-button {
  -webkit-appearance: none;
  margin: 0;
}
input[type=number] {
  -moz-appearance: textfield;
}

/* 横屏模式调整 */
@media screen and (orientation: landscape) {
  .modal-sheet {
    max-height: 70vh;
  }
  
  .modal-symbol {
    font-size: 16px;
  }
  
  .info-row {
    font-size: 12px;
  }
  
  .info-value {
    font-size: 13px;
  }
  
  .qty-input {
    font-size: 16px;
  }
  
  .action-buttons {
    margin-top: 12px;
  }
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .modal-sheet {
    padding: 16px 16px 20px;
  }
  
  .modal-symbol {
    font-size: 16px;
  }
  
  .info-row {
    font-size: 12px;
  }
  
  .info-value {
    font-size: 13px;
  }
  
  .qty-input {
    font-size: 16px;
  }
  
  .action-buttons {
    margin-top: 12px;
  }
}
</style>