<template>
  <div class="stats-card">
    <div class="stats-header">
      <span class="stats-title">交易统计</span>
    </div>
    <div class="stats-content">
      <div class="stat-item">
        <div class="stat-value">{{ statistics.totalTrades }}</div>
        <div class="stat-label">总交易</div>
      </div>
      <div class="stat-divider"></div>
      <div class="stat-item">
        <div class="stat-value">{{ statistics.winRate }}%</div>
        <div class="stat-label">胜率</div>
      </div>
      <div class="stat-divider"></div>
      <div class="stat-item">
        <div class="stat-value" :class="{ profit: statistics.totalProfit > 0, loss: statistics.totalProfit < 0 }">
          {{ statistics.totalProfitFormatted }}
        </div>
        <div class="stat-label">总盈亏</div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

interface Props {
  totalTrades?: number
  winRate?: number
  totalProfit?: number
}

const props = withDefaults(defineProps<Props>(), {
  totalTrades: 0,
  winRate: 0,
  totalProfit: 0
})

const statistics = computed(() => {
  const totalProfit = props.totalProfit ?? 0
  const absTotalProfit = Math.abs(totalProfit)
  return {
    totalTrades: props.totalTrades ?? 0,
    winRate: (props.winRate ?? 0).toFixed(2),
    totalProfit: totalProfit,
    totalProfitFormatted: (totalProfit > 0 ? '+' : '') + absTotalProfit.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  }
})
</script>

<style scoped>
/* 卡片基础样式 */
.stats-card {
  background: #ffffff;
  border-radius: 12px;
  border: 1px solid #e5e7eb;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
  transition: all 0.2s ease;
  overflow: hidden;
  margin-bottom: 12px;
  padding: 0;
}

.stats-card:hover {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
}

.stats-card:active {
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  transform: translateY(0);
}

/* 卡片头部 */
.stats-header {
  padding: 16px;
  border-bottom: 1px solid var(--color-border-light);
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.stats-title {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

/* 统计卡片内容 */
.stats-content {
  padding: 16px;
  display: flex;
  align-items: center;
  justify-content: space-around;
  flex-wrap: wrap;
  gap: 12px;
}

.stat-item {
  flex: 1;
  min-width: 80px;
  text-align: center;
}

.stat-value {
  font-size: var(--font-size-xl);
  font-weight: var(--font-weight-bold);
  color: var(--color-text-primary);
  margin-bottom: var(--space-xs);
  line-height: 1.2;
}

.stat-value.profit {
  color: var(--color-danger);
}

.stat-value.loss {
  color: var(--color-success);
}

.stat-label {
  font-size: var(--font-size-xs);
  color: var(--color-text-muted);
  font-weight: var(--font-weight-medium);
}

.stat-divider {
  width: 1px;
  height: 30px;
  background: var(--color-border-light);
  margin: 0 var(--space-sm);
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .stats-header {
    padding: var(--space-md);
  }
  
  .stats-content {
    padding: var(--space-md);
  }
  
  .stat-value {
    font-size: var(--font-size-xl);
  }
  
  .stat-divider {
    height: 30px;
    margin: 0 var(--space-sm);
  }
}
</style>