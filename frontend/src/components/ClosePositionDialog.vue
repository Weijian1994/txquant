<script setup lang="ts">
import { ref, watch, computed, inject } from 'vue'
import { Popup, showToast } from 'vant'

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
}

const props = defineProps<{
  show: boolean
  position: Position | null
}>()

const emit = defineEmits(['update:show', 'confirm', 'cancel'])

const closeQty = ref(1)
const modal = inject('modal') as any

// 当弹窗打开且有持仓数据时，默认填入全部手数
watch(() => props.show, (newVal) => {
  if (newVal) {
    modal?.show()
    if (props.position) {
      closeQty.value = props.position.volume
    }
  } else {
    modal?.hide()
  }
})

const isLong = computed(() => props.position?.direction === 'long')
const pnlIsPositive = computed(() => (props.position?.unrealized_pnl ?? 0) >= 0)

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
  emit('confirm', closeQty.value)
}

function formatCurrency(val: number) {
  return `¥${val.toFixed(2)}`
}

function formatPnl(val: number, percent: number) {
  const sign = val >= 0 ? '+' : ''
  const pPercent = percent >= 0 ? '+' : ''
  return `${sign}${formatCurrency(val)} (${pPercent}${percent.toFixed(2)}%)`
}
</script>

<template>
  <Popup
    :show="props.show"
    @update:show="emit('update:show', $event)"
    position="bottom"
    round
    safe-area-inset-bottom
    teleport="body"
    class="close-position-popup"
    :overlay-style="{ backdropFilter: 'blur(4px)' }"
    :z-index="3000"
  >
    <div class="modal-sheet" v-if="props.position">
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
          <span :class="['info-value', 'profit-value', pnlIsPositive ? 'profit-positive' : 'profit-negative']">
            {{ formatPnl(props.position.unrealized_pnl, props.position.pnl_percent) }}
          </span>
        </div>
        <div class="info-row">
          <span class="info-label">手续费</span>
          <span class="info-value">{{ formatCurrency(props.position.fee) }}</span>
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
  border-radius: 32px 32px 0 0;
  padding: 24px 20px 30px;
  padding-bottom: calc(30px + env(safe-area-inset-bottom, 0px));
  box-shadow: 0 -8px 30px rgba(0, 0, 0, 0.08);
}

/* 头部 */
.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}

.title-section {
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
}

.modal-symbol {
  font-size: 24px;
  font-weight: 700;
  color: #1E2A3A;
  letter-spacing: -0.3px;
}

/* 方向标签：多单红色，空单绿色（红涨绿跌） */
.modal-direction {
  font-size: 13px;
  font-weight: 600;
  padding: 4px 10px;
  border-radius: 30px;
}
.modal-direction.long {
  background: rgba(229, 69, 69, 0.12);
  color: #E54545;
}
.modal-direction.short {
  background: rgba(44, 122, 77, 0.12);
  color: #2C7A4D;
}

.close-btn {
  background: #F0F2F5;
  border: none;
  width: 36px;
  height: 36px;
  border-radius: 36px;
  font-size: 20px;
  color: #6C7A8F;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: 0.2s;
}
.close-btn:active {
  background: #E4E6EA;
  transform: scale(0.94);
}

/* 持仓详情卡片 */
.detail-card {
  background: #F8F9FC;
  border-radius: 24px;
  padding: 16px;
  margin-bottom: 24px;
  border: 1px solid #EDEFF2;
}

.info-row {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 14px;
  font-size: 14px;
}
.info-row:last-child {
  margin-bottom: 0;
}

.info-label {
  color: #6C7A8F;
}
.info-value {
  font-weight: 500;
  color: #1E2A3A;
}
.profit-value {
  font-weight: 600;
}
/* 红涨绿跌 */
.profit-positive {
  color: #E54545;
}
.profit-negative {
  color: #2C7A4D;
}

/* 数量调节区 */
.qty-section {
  margin-bottom: 28px;
}

.qty-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 12px;
  font-size: 14px;
  font-weight: 500;
  color: #1E2A3A;
}

.max-tag {
  background: #F0F2F5;
  padding: 4px 10px;
  border-radius: 40px;
  font-size: 12px;
  color: #E67E22;
  font-weight: 500;
}

.stepper {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #F8F9FC;
  border-radius: 60px;
  padding: 4px;
  border: 1px solid #EDEFF2;
}

.step-btn {
  width: 48px;
  height: 52px;
  background: transparent;
  border: none;
  font-size: 26px;
  font-weight: 500;
  color: #E67E22;
  cursor: pointer;
  border-radius: 60px;
  transition: 0.15s;
  display: flex;
  align-items: center;
  justify-content: center;
}
.step-btn:active {
  background: #EDEFF2;
}
.step-btn.disabled {
  opacity: 0.3;
  pointer-events: none;
}

.qty-input {
  flex: 1;
  text-align: center;
  font-size: 26px;
  font-weight: 700;
  background: transparent;
  border: none;
  color: #1E2A3A;
  font-family: monospace;
}
.qty-input:focus {
  outline: none;
}

/* 按钮组 */
.action-buttons {
  display: flex;
  gap: 12px;
}

.btn-cancel {
  flex: 1;
  background: #F0F2F5;
  border: none;
  border-radius: 60px;
  padding: 12px 0;
  font-size: 15px;
  font-weight: 600;
  color: #6C7A8F;
  cursor: pointer;
  transition: 0.2s;
}
.btn-cancel:active {
  background: #E4E6EA;
  transform: scale(0.97);
}

.btn-next {
  flex: 1;
  background: linear-gradient(105deg, #E67E22, #D35400);
  border: none;
  border-radius: 60px;
  padding: 12px 0;
  font-size: 15px;
  font-weight: 700;
  color: white;
  cursor: pointer;
  transition: 0.2s;
  box-shadow: 0 4px 10px rgba(230, 126, 34, 0.25);
}
.btn-next:active {
  transform: scale(0.97);
  background: linear-gradient(105deg, #D35400, #BA4A00);
}

input[type=number]::-webkit-inner-spin-button,
input[type=number]::-webkit-outer-spin-button {
  -webkit-appearance: none;
  margin: 0;
}
input[type=number] {
  -moz-appearance: textfield;
}
</style>