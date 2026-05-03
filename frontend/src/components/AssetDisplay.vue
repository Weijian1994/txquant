<template>
  <div class="asset-card">
    <div class="asset-header">
      <div class="asset-header-left">
        <h3 class="asset-title">账户资产</h3>
        <NonTradingTimeTip :is-trading-time="isTradingTime" :show-asset="showAsset" />
      </div>
      <button class="asset-toggle-btn" @click="toggleAssetVisibility" :title="showAsset ? '隐藏资产' : '显示资产'">
        <svg v-if="showAsset" class="toggle-icon" xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"></path><circle cx="12" cy="12" r="3"></circle></svg>
        <svg v-else class="toggle-icon" xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9.88 9.88a3 3 0 1 0 4.24 4.24"></path><path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68"></path><path d="M6.61 6.61A13.526 13.526 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61"></path><line x1="2" x2="22" y1="2" y2="22"></line></svg>
      </button>
    </div>
    <div class="asset-row">
      <span class="asset-label">总资产</span>
      <transition name="fade" mode="out-in">
        <span key="total" class="asset-value total-value">{{ showAsset ? (dataStatus === 'ok' ? formatMoney(totalAsset) : '--') : '***' }}</span>
      </transition>
    </div>
    <div class="asset-row">
      <span class="asset-label">今日盈亏</span>
      <div class="asset-value-container">
        <div class="pnl-with-info">
          <transition name="fade" mode="out-in">
            <span key="pnl" class="asset-value" :class="todayPnlClass">{{ showAsset ? (dataStatus === 'ok' ? todayPnlText : '--') : '***' }}</span>
          </transition>
        </div>
        <button v-if="showAsset && dataStatus === 'ok'" class="pnl-detail-btn" @click="showPnlDetail()" title="查看盈亏详情">
          <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><line x1="12" y1="16" x2="12" y2="12"></line><line x1="12" y1="8" x2="12.01" y2="8"></line></svg>
        </button>
      </div>
    </div>
    <div v-if="showAsset && dataStatus !== 'ok'" class="asset-note">
      {{ dataNote || '数据不可用：未连接实盘数据源' }}
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { usePnlDetail } from '../composables/usePnlDetail'
import NonTradingTimeTip from './NonTradingTimeTip.vue'

interface Props {
  totalAsset: number
  todayPnl?: number
  realizedPnl?: number
  floatingPnl?: number
  isTradingTime: boolean
  showAsset: boolean
  dataStatus?: 'ok' | 'unavailable' | 'local'
  dataNote?: string
}

const props = withDefaults(defineProps<Props>(), {
  todayPnl: 0,
  realizedPnl: 0,
  floatingPnl: 0,
  dataStatus: 'ok',
  dataNote: ''
})

const emit = defineEmits<{
  (e: 'toggle-asset'): void
}>()

// 提取公共函数处理盈亏值的格式化
function getPnlDisplay(n: number) {
  const absN = Math.abs(n)
  if (n > 0) return { text: '+' + absN.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }), class: 'profit-positive' }
  if (n < 0) return { text: '-' + absN.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }), class: 'profit-negative' }
  return { text: '0.00', class: 'profit-neutral' }
}

const todayPnlText = computed(() => {
  const n = props.todayPnl ?? 0
  return getPnlDisplay(n).text
})

const todayPnlClass = computed(() => {
  if (props.dataStatus !== 'ok') return 'profit-neutral'
  const n = props.todayPnl ?? 0
  return getPnlDisplay(n).class
})

function formatMoney(n: number) {
  const value = n ?? 0
  return '¥' + value.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function toggleAssetVisibility() {
  emit('toggle-asset')
}

function showPnlDetail() {
  const { showPnlDetail } = usePnlDetail()
  showPnlDetail({
    todayPnl: props.todayPnl,
    realizedPnl: props.realizedPnl,
    floatingPnl: props.floatingPnl,
    showAsset: props.showAsset
  })
}
</script>

<style scoped>
/* 资产卡片 */
.asset-card {
  background: linear-gradient(150deg, #ffffff, #f9fcff);
  border-radius: 20px;
  padding: 14px;
  margin-bottom: 10px;
  box-shadow: 0 6px 12px -8px rgba(37, 99, 235, 0.2), 0 0 0 1px rgba(37, 99, 235, 0.05);
  transition: box-shadow 0.3s ease, transform 0.2s ease;
  cursor: pointer;
}

.asset-card:hover {
  box-shadow: 0 16px 30px -10px rgba(37, 99, 235, 0.25);
  transform: translateY(-2px);
}

.asset-card:active {
  box-shadow: 0 20px 36px -12px rgba(37, 99, 235, 0.3);
  transform: translateY(-4px);
}

.asset-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.asset-row:last-child {
  margin-bottom: 0;
}

.asset-note {
  margin-top: 6px;
  font-size: 12px;
  color: var(--color-text-muted);
  line-height: 1.4;
}

.asset-label {
  font-size: 15px;
  color: var(--color-text-muted);
  font-weight: 500;
}

.asset-value,
.asset-value.total-value,
.asset-value.profit-positive,
.asset-value.profit-negative {
  font-weight: 700 !important;
  line-height: 1.2;
}

.asset-value {
  font-size: 24px;
  color: var(--color-text-primary);
  letter-spacing: -0.5px;
  transition: all var(--transition-normal);
}

.asset-value.profit-positive {
  color: var(--color-danger);
}

.asset-value.profit-negative {
  color: var(--color-success);
}

.asset-value.profit-neutral {
  color: var(--color-text-primary);
}

/* 资产卡片头部 */
.asset-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
  padding-bottom: 10px;
  border-bottom: 1px solid rgba(37, 99, 235, 0.1);
}

.asset-header-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.asset-title {
  font-size: 18px;
  font-weight: 600;
  color: var(--color-text-primary);
  margin: 0;
}

/* 资产切换按钮 */
.asset-toggle-btn {
  background: linear-gradient(135deg, rgba(37, 99, 235, 0.1), rgba(37, 99, 235, 0.05));
  border: 1px solid rgba(37, 99, 235, 0.2);
  border-radius: 50%;
  width: 24px;
  height: 24px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all 0.2s ease;
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.08);
  -webkit-tap-highlight-color: transparent;
  color: var(--color-primary);
}

.asset-toggle-btn:hover {
  background: linear-gradient(135deg, rgba(37, 99, 235, 0.15), rgba(37, 99, 235, 0.1));
  transform: scale(1.05);
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.2);
}

.asset-toggle-btn:active {
  transform: scale(0.95);
  box-shadow: 0 2px 6px rgba(37, 99, 235, 0.15);
}

.toggle-icon {
  transition: all 0.3s ease;
  stroke: var(--color-primary);
}

/* 过渡动画 */
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.3s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
  transform: scale(0.95);
}

/* 盈亏信息容器 */
.asset-value-container {
  display: flex;
  align-items: center;
  gap: 6px;
}

.pnl-with-info {
  display: flex;
  align-items: center;
  gap: 2px;
}

.pnl-info {
  display: flex;
  align-items: center;
  gap: 4px;
}

/* 盈亏详情按钮 */
.pnl-detail-btn {
  background: #f3f4f6;
  border: 1px solid #e5e7eb;
  border-radius: 50%;
  width: 18px;
  height: 18px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  transition: all 0.2s ease;
  -webkit-tap-highlight-color: transparent;
  color: #6b7280;
}

.pnl-detail-btn:hover {
  background: #e5e7eb;
  color: #374151;
  transform: scale(1.05);
}

.pnl-detail-btn:active {
  background: #d1d5db;
  transform: scale(0.95);
}
</style>
