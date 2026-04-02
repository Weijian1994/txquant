<script setup lang="ts">
import { ref, onMounted, computed, watch } from 'vue'
import { useRouter } from 'vue-router'
import { showToast, showConfirmDialog, Pagination } from 'vant'
import { getTradingRecords, getTradingStatistics, exportTradingRecords, getTradingSymbols } from '../api/tradingRecord'

const router = useRouter()

// 模拟交易数据
const mockRecords = [
  {
    id: 1,
    time: '2026-03-31',
    symbol: 'rb2605',
    direction: 'buy',
    price: 3850,
    volume: 1,
    profit: 150,
    status: 'completed'
  },
  {
    id: 2,
    time: '2026-03-31',
    symbol: 'ag2608',
    direction: 'sell',
    price: 4200,
    volume: 2,
    profit: -80,
    status: 'completed'
  },
  {
    id: 3,
    time: '2026-03-31',
    symbol: 'rb2605',
    direction: 'sell',
    price: 3830,
    volume: 1,
    profit: 20,
    status: 'completed'
  },
  {
    id: 4,
    time: '2026-03-30',
    symbol: 'cu2606',
    direction: 'buy',
    price: 68000,
    volume: 1,
    profit: 300,
    status: 'completed'
  },
  {
    id: 5,
    time: '2026-03-30',
    symbol: 'ag2608',
    direction: 'buy',
    price: 4150,
    volume: 1,
    profit: 50,
    status: 'completed'
  },
  {
    id: 6,
    time: '2026-03-29',
    symbol: 'rb2605',
    direction: 'buy',
    price: 3820,
    volume: 2,
    profit: 60,
    status: 'completed'
  },
  {
    id: 7,
    time: '2026-03-29',
    symbol: 'cu2606',
    direction: 'sell',
    price: 67800,
    volume: 1,
    profit: -200,
    status: 'completed'
  },
  {
    id: 8,
    time: '2026-03-28',
    symbol: 'ag2608',
    direction: 'sell',
    price: 4180,
    volume: 1,
    profit: 30,
    status: 'completed'
  },
  {
    id: 9,
    time: '2026-03-28',
    symbol: 'rb2605',
    direction: 'sell',
    price: 3840,
    volume: 1,
    profit: -10,
    status: 'completed'
  },
  {
    id: 10,
    time: '2026-03-27',
    symbol: 'cu2606',
    direction: 'buy',
    price: 67500,
    volume: 1,
    profit: 300,
    status: 'completed'
  },
  {
    id: 11,
    time: '2026-03-27',
    symbol: 'ag2608',
    direction: 'buy',
    price: 4120,
    volume: 2,
    profit: 60,
    status: 'completed'
  },
  {
    id: 12,
    time: '2026-03-26',
    symbol: 'rb2605',
    direction: 'buy',
    price: 3800,
    volume: 1,
    profit: 40,
    status: 'completed'
  }
]

// 模拟统计数据
const mockStatistics = {
  totalTrades: 12,
  winRate: 75,
  avgProfit: 70,
  totalProfit: 840
}

// 交易数据
const tradeRecords = ref<any[]>([])
const statisticsData = ref({
  totalTrades: 0,
  winRate: 0,
  avgProfit: 0,
  totalProfit: 0
})

// 筛选条件
const timeRange = ref('today')
const selectedSymbol = ref('all')

// 交易品种列表
const symbols = ref<Array<{value: string, label: string}>>([])

// 分页数据
const currentPage = ref(1)
const pageSize = ref(10) // 调整为每页10条
const totalRecords = ref(0)

// 加载状态
const loading = ref(false)
const statsLoading = ref(false)
const exportLoading = ref(false)

// 页面加载状态
const pageLoading = ref(true)



// 格式化日期，去掉年份
function formatDate(dateString: string): string {
  const date = dateString.split('-')
  if (date.length === 3) {
    return `${date[1]}-${date[2]}`
  }
  return dateString
}

// 计算统计信息
const statistics = computed(() => {
  return {
    totalTrades: statisticsData.value.totalTrades,
    winRate: statisticsData.value.winRate.toFixed(2),
    avgProfit: statisticsData.value.avgProfit.toFixed(2),
    totalProfit: statisticsData.value.totalProfit
  }
})



// 加载交易记录
async function loadTradingRecords() {
  loading.value = true
  try {
    const response = await getTradingRecords(
      timeRange.value,
      selectedSymbol.value === 'all' ? undefined : selectedSymbol.value,
      currentPage.value,
      pageSize.value
    )
    tradeRecords.value = response.data.data.records
    totalRecords.value = response.data.data.total
  } catch (error) {
    console.error('获取交易记录失败:', error)
    showToast('网络错误，请稍后重试')
  } finally {
    loading.value = false
    // 所有数据加载完成后设置页面加载状态为false
    if (!loading.value && !statsLoading.value) {
      pageLoading.value = false
    }
  }
}

// 加载统计数据
async function loadStatistics() {
  statsLoading.value = true
  try {
    const response = await getTradingStatistics(
      timeRange.value,
      selectedSymbol.value === 'all' ? undefined : selectedSymbol.value
    )
    statisticsData.value = response.data.data
  } catch (error) {
    console.error('获取统计数据失败:', error)
  } finally {
    statsLoading.value = false
    // 所有数据加载完成后设置页面加载状态为false
    if (!loading.value && !statsLoading.value) {
      pageLoading.value = false
    }
  }
}

// 加载交易品种列表
async function loadSymbols() {
  try {
    const response = await getTradingSymbols()
    symbols.value = response.data.data
  } catch (error) {
    console.error('获取交易品种列表失败:', error)
  } finally {
    // 所有数据加载完成后设置页面加载状态为false
    if (!loading.value && !statsLoading.value) {
      pageLoading.value = false
    }
  }
}

// 导出功能
async function exportToCSV() {
  // 检查是否有交易记录
  if (tradeRecords.value.length === 0) {
    showToast('暂无交易记录，无法导出')
    return
  }
  
  exportLoading.value = true
  try {
    // 模拟API调用延迟
    await new Promise(resolve => setTimeout(resolve, 500))
    
    // 处理文件下载
    const headers = ['时间', '品种', '方向', '价格', '数量', '盈亏', '状态']
    const rows = tradeRecords.value.map(record => [
      record.time,
      record.symbol,
      record.direction === 'buy' ? '买入' : '卖出',
      record.price,
      record.volume,
      record.profit,
      record.status === 'completed' ? '已成交' : '未成交'
    ])
    
    const csvContent = [
      headers.join(','),
      ...rows.map(row => row.join(','))
    ].join('\n')
    
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' })
    const link = document.createElement('a')
    if (link.download !== undefined) {
      const url = URL.createObjectURL(blob)
      link.setAttribute('href', url)
      link.setAttribute('download', `交易记录_${new Date().toISOString().split('T')[0]}.csv`)
      link.style.visibility = 'hidden'
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      showToast('导出成功')
    }
  } catch (error) {
    console.error('导出交易记录失败:', error)
    showToast('导出失败，请稍后重试')
  } finally {
    exportLoading.value = false
  }
}

// 分页处理
function handlePageChange(page: number) {
  currentPage.value = page
  loadTradingRecords()
}

function handleSizeChange(size: number) {
  pageSize.value = size
  currentPage.value = 1
  loadTradingRecords()
}

// 监听筛选条件变化
watch([timeRange, selectedSymbol], () => {
  currentPage.value = 1
  loadTradingRecords()
  loadStatistics()
})

onMounted(() => {
  loadSymbols()
  loadTradingRecords()
  loadStatistics()
  console.log('交易记录页面加载')
})
</script>

<template>
  <div class="page">
    <!-- 页面加载状态 -->
    <div v-if="pageLoading" class="page-loading">
      <div class="page-loading-spinner"></div>
      <div class="page-loading-text">正在加载交易记录...</div>
    </div>
    
    <!-- 头部 -->
    <div class="header">
      <span class="header-icon back-icon" @click="router.back()">←</span>
      <span class="header-title">交易记录</span>
      <span 
        class="header-icon export-icon" 
        @click="exportToCSV" 
        title="导出"
        :class="{ 'loading': exportLoading }"
      >
        <span v-if="!exportLoading">📥</span>
        <span v-else class="loading-spinner-small"></span>
      </span>
    </div>

    <!-- 筛选器 -->
    <div class="filter-section">
      <div class="filter-row">
        <span class="filter-label">时间范围</span>
        <div class="filter-options">
          <button 
            class="filter-btn" 
            :class="{ active: timeRange === 'today' }"
            @click="timeRange = 'today'"
          >
            今日
          </button>
          <button 
            class="filter-btn" 
            :class="{ active: timeRange === 'week' }"
            @click="timeRange = 'week'"
          >
            本周
          </button>
          <button 
            class="filter-btn" 
            :class="{ active: timeRange === 'month' }"
            @click="timeRange = 'month'"
          >
            本月
          </button>
        </div>
      </div>
      <div class="filter-row">
        <span class="filter-label">交易品种</span>
        <div class="filter-options">
          <button 
            class="filter-btn" 
            :class="{ active: selectedSymbol === 'all' }"
            @click="selectedSymbol = 'all'"
          >
            全部
          </button>
          <button 
            v-for="symbol in symbols" 
            :key="symbol.value"
            class="filter-btn" 
            :class="{ active: selectedSymbol === symbol.value }"
            @click="selectedSymbol = symbol.value"
          >
            {{ symbol.label }}
          </button>
        </div>
      </div>
    </div>

    <!-- 统计信息 -->
    <div class="stats-section">
      <div class="stat-card">
        <div class="stat-icon">📊</div>
        <div class="stat-label">总交易</div>
        <div class="stat-value">{{ statistics.totalTrades }} 笔</div>
      </div>
      <div class="stat-card">
        <div class="stat-icon">🎯</div>
        <div class="stat-label">胜率</div>
        <div class="stat-value">{{ statistics.winRate }}%</div>
      </div>
      <div class="stat-card">
        <div class="stat-icon">💰</div>
        <div class="stat-label">平均盈亏</div>
        <div class="stat-value" :class="{ profit: parseFloat(statistics.avgProfit) > 0, loss: parseFloat(statistics.avgProfit) < 0 }">
          {{ parseFloat(statistics.avgProfit) > 0 ? '+' : '' }}{{ statistics.avgProfit }}
        </div>
      </div>
    </div>

    <!-- 交易表格 -->
    <div class="table-section">
      <div class="table-header">
        <div class="table-col time">时间</div>
        <div class="table-col symbol">品种</div>
        <div class="table-col direction">方向</div>
        <div class="table-col price">价格</div>
        <div class="table-col volume">数量</div>
        <div class="table-col profit">盈亏</div>
      </div>
      <div class="table-body">
        <div v-if="loading" class="loading-state">
          <div class="loading-spinner"></div>
          <div class="loading-text">正在加载交易记录...</div>
        </div>
        <div v-else-if="tradeRecords.length === 0" class="empty-state">
          <div class="empty-icon">📊</div>
          <div class="empty-text">暂无交易记录</div>
          <div class="empty-subtext">开始您的第一笔交易吧</div>
        </div>
        <div v-else>
          <div 
            v-for="record in tradeRecords" 
            :key="record.id"
            class="table-row"
          >
            <div class="table-col time">{{ formatDate(record.time) }}</div>
            <div class="table-col symbol">{{ record.symbol }}</div>
            <div class="table-col direction" :class="record.direction">
              {{ record.direction === 'buy' ? '买入' : '卖出' }}
            </div>
            <div class="table-col price">{{ record.price.toLocaleString() }}</div>
            <div class="table-col volume">{{ record.volume }}</div>
            <div class="table-col profit" :class="{ profit: record.profit > 0, loss: record.profit < 0 }">
              {{ record.profit > 0 ? '+' : '' }}{{ record.profit.toLocaleString() }}
            </div>
          </div>
        </div>
      </div>
      
      <!-- 分页 -->
      <div v-if="tradeRecords.length > 0" class="pagination-section">
        <Pagination
          v-model:current="currentPage"
          v-model:page-size="pageSize"
          :page-sizes="[10, 20, 50]"
          layout="total, sizes, prev, pager, next, jumper"
          :total="totalRecords"
          @size-change="handleSizeChange"
          @current-change="handlePageChange"
        />
      </div>
    </div>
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
  transition: all var(--transition-normal);
  background: var(--color-bg-overlay);
  backdrop-filter: blur(20px) saturate(180%);
  -webkit-backdrop-filter: blur(20px) saturate(180%);
  box-shadow: var(--shadow-header);
  border-bottom: 1px solid rgba(0, 0, 0, 0.05);
  padding: var(--space-md);
  padding-top: calc(var(--space-md) + var(--safe-area-inset-top));
  display: flex;
  justify-content: space-between;
  align-items: center;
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
}

.header-icon {
  font-size: 22px;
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

/* 页面内容 */
.page {
  min-height: 100%;
  padding-top: calc(72px + env(safe-area-inset-top));
  padding-bottom: calc(64px + env(safe-area-inset-bottom));
  background: #ffffff;
  font-family: var(--font-family);
  padding: 12px;
  box-sizing: border-box;
  transition: all 0.3s ease;
}

/* 顶部间距调整 */
.filter-section {
  margin-top: 0;
}

/* 筛选器 */
.filter-section {
  background: #ffffff;
  border-radius: 16px;
  padding: 14px;
  margin-bottom: 12px;
  border: 1px solid #f0f4fa;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06);
  transition: all 0.2s ease;
}

.filter-section:hover {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
}

.filter-section:active {
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  transform: translateY(0);
}

.filter-row {
  margin-bottom: 12px;
}

.filter-row:last-child {
  margin-bottom: 0;
}

.filter-label {
  display: block;
  font-size: 14px;
  font-weight: 600;
  color: #475569;
  margin-bottom: 10px;
}

.filter-options {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
}

.filter-btn {
  padding: 6px 14px;
  border: 1px solid #e2e8f0;
  border-radius: 18px;
  background: #ffffff;
  font-size: 13px;
  color: #64748b;
  cursor: pointer;
  transition: all 0.2s;
  font-weight: 500;
}

.filter-btn:active {
  transform: scale(0.95);
}

.filter-btn.active {
  background: #2563eb;
  color: #ffffff;
  border-color: #2563eb;
  box-shadow: 0 1px 4px rgba(37, 99, 235, 0.2);
}

/* 统计信息 */
.stats-section {
  display: flex;
  gap: 10px;
  padding: 14px;
  background: #ffffff;
  margin-bottom: 12px;
  border-radius: 16px;
  border: 1px solid #f0f4fa;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06);
  transition: all 0.2s ease;
}

.stats-section:hover {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
}

.stats-section:active {
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  transform: translateY(0);
}

.stat-card {
  flex: 1;
  background: #f8fafc;
  padding: 14px 10px;
  border-radius: 16px;
  text-align: center;
  transition: transform 0.2s, box-shadow 0.2s;
  display: flex;
  flex-direction: column;
  align-items: center;
  border: 1px solid #e2e8f0;
}

.stat-card:hover {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
  border-color: #2563eb;
}

.stat-card:active {
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  transform: translateY(0);
  border-color: #e2e8f0;
}

.stat-icon {
  font-size: 20px;
  margin-bottom: 6px;
  opacity: 0.8;
}

.stat-label {
  font-size: 11px;
  color: #64748b;
  margin-bottom: 4px;
  font-weight: 500;
}

.stat-value {
  font-size: 18px;
  font-weight: 700;
  color: #1e293b;
  line-height: 1.2;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}

.stat-value.profit {
  color: #ef4444;
}

.stat-value.loss {
  color: #10b981;
}

/* 交易表格 */
.table-section {
  background: #ffffff;
  overflow: hidden;
  border-radius: 16px;
  margin-bottom: 10px;
  border: 1px solid #f0f4fa;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06);
  transition: all 0.2s ease;
}

.table-section:hover {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
}

.table-section:active {
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  transform: translateY(0);
}

.table-header {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr 1fr 1fr 1fr;
  padding: 12px;
  background: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
  font-size: 12px;
  font-weight: 600;
  color: #475569;
  text-align: center;
  position: sticky;
  top: 0;
  z-index: 10;
}

.table-header .table-col.time {
  text-align: left;
  padding-left: 8px;
}

.table-body {
  padding: 0;
}

.table-row {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr 1fr 1fr 1fr;
  padding: 10px;
  border-bottom: 1px solid #f1f5f9;
  font-size: 13px;
  text-align: center;
  align-items: center;
  transition: background-color 0.2s;
}

.table-row:last-child {
  border-bottom: none;
}

.table-row:active {
  background: #f8fafc;
  transform: translateY(-1px);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
}

.table-col {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  padding: 0 3px;
}

.table-col.time {
  font-size: 11px;
  color: #94a3b8;
  text-align: left;
  padding-left: 8px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.table-col.symbol {
  font-weight: 600;
  color: #1e293b;
  font-size: 12px;
}

.table-col.direction.buy {
  color: #ef4444;
  font-weight: 600;
  font-size: 12px;
}

.table-col.direction.sell {
  color: #10b981;
  font-weight: 600;
  font-size: 12px;
}

.table-col.price {
  color: #1e293b;
  font-weight: 500;
  font-size: 12px;
}

.table-col.volume {
  color: #64748b;
  font-size: 12px;
}

.table-col.profit.profit {
  color: #ef4444;
  font-weight: 600;
  font-size: 13px;
}

.table-col.profit.loss {
  color: #10b981;
  font-weight: 600;
  font-size: 13px;
}

/* 页面加载状态 */
.page-loading {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: #ffffff;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  z-index: 9999;
  transition: opacity 0.3s ease;
}

.page-loading-spinner {
  width: 40px;
  height: 40px;
  border: 3px solid #f3f3f3;
  border-top: 3px solid #2563eb;
  border-radius: 50%;
  animation: spin 1s linear infinite;
  margin-bottom: 16px;
}

.page-loading-text {
  font-size: 14px;
  color: #64748b;
  font-weight: 500;
}

/* 加载状态 */
.loading-state {
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  padding: 40px 20px;
  color: #64748b;
}

.loading-spinner {
  width: 30px;
  height: 30px;
  border: 2px solid #f3f3f3;
  border-top: 2px solid #2563eb;
  border-radius: 50%;
  animation: spin 1s linear infinite;
  margin-bottom: 12px;
}

.loading-spinner-small {
  width: 16px;
  height: 16px;
  border: 2px solid #f3f3f3;
  border-top: 2px solid #2563eb;
  border-radius: 50%;
  animation: spin 1s linear infinite;
  display: inline-block;
}

@keyframes spin {
  0% { transform: rotate(0deg); }
  100% { transform: rotate(360deg); }
}

/* 导出按钮加载状态 */
.export-icon.loading {
  pointer-events: none;
  opacity: 0.7;
}

/* 过渡动画 */
.filter-btn {
  transition: all 0.2s ease;
}

.stat-card {
  transition: all 0.3s cubic-bezier(0.2, 0.9, 0.3, 1);
}

.table-row {
  transition: all 0.2s ease;
}

/* 响应式设计 */
@media screen and (max-width: 390px) {
  .header-title {
    font-size: var(--font-size-2xl);
  }
  
  .header-icon {
    width: 40px;
    height: 40px;
  }
  
  .page {
    padding: var(--space-md);
  }
  
  .filter-section {
    padding: 10px;
    margin-bottom: 10px;
  }
  
  .filter-label {
    font-size: 12px;
    margin-bottom: 6px;
  }
  
  .filter-btn {
    padding: 5px 10px;
    font-size: 12px;
  }
  
  .stats-section {
    padding: 10px;
    margin-bottom: 10px;
  }
  
  .stat-card {
    padding: 10px 6px;
  }
  
  .stat-icon {
    font-size: 18px;
    margin-bottom: 4px;
  }
  
  .stat-label {
    font-size: 10px;
  }
  
  .stat-value {
    font-size: 16px;
  }
  
  .table-section {
    margin-bottom: 10px;
  }
  
  .table-header {
    padding: 8px;
    font-size: 10px;
  }
  
  .table-row {
    padding: 8px;
    font-size: 12px;
  }
  
  .table-col {
    padding: 0 2px;
  }
  
  .table-col.time {
    font-size: 10px;
    text-align: left;
    padding-left: 8px;
  }
  
  .table-col.symbol,
  .table-col.direction,
  .table-col.price,
  .table-col.volume {
    font-size: 11px;
  }
  
  .table-col.profit.profit,
  .table-col.profit.loss {
    font-size: 12px;
  }
}

/* 加载状态 */
.loading-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 40px 20px;
  color: #64748b;
}

.loading-spinner {
  width: 24px;
  height: 24px;
  border: 2px solid #e2e8f0;
  border-top: 2px solid #2563eb;
  border-radius: 50%;
  animation: spin 1s linear infinite;
  margin-bottom: 12px;
}

@keyframes spin {
  0% { transform: rotate(0deg); }
  100% { transform: rotate(360deg); }
}

.loading-text {
  font-size: 14px;
  color: #64748b;
}

/* 空状态 */
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 60px 20px;
  color: #94a3b8;
  text-align: center;
}

.empty-icon {
  font-size: 56px;
  margin-bottom: 16px;
  opacity: 0.6;
}

.empty-text {
  font-size: 16px;
  color: #64748b;
  margin-bottom: 8px;
  font-weight: 500;
}

.empty-subtext {
  font-size: 14px;
  color: #94a3b8;
  line-height: 1.4;
}

/* 头部图标样式 */
.back-icon {
  font-size: 22px;
}

.export-icon {
  font-size: 22px;
}

/* 分页样式 */
.pagination-section {
  padding: 12px;
  background: #ffffff;
  border-top: 1px solid #f1f5f9;
  display: flex;
  justify-content: center;
  align-items: center;
  border-radius: 0 0 16px 16px;
}

/* 横屏模式 */
@media screen and (orientation: landscape) {
  .page {
    padding-bottom: calc(48px + env(safe-area-inset-bottom));
  }
  
  .table-body {
    max-height: 250px;
  }
  
  .empty-state {
    padding: 40px 20px;
  }
  
  .pagination-section {
    padding: 8px;
  }
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .header-title {
    font-size: 26px;
  }
  
  .header-icon {
    width: 40px;
    height: 40px;
  }
  
  .page {
    padding: 12px;
  }
  
  .filter-section {
    padding: 14px;
    margin-bottom: 10px;
  }
  
  .filter-label {
    font-size: 12px;
    margin-bottom: 6px;
  }
  
  .filter-btn {
    padding: 6px 14px;
    font-size: 13px;
  }
  
  .stats-section {
    padding: 14px;
    margin-bottom: 10px;
  }
  
  .stat-card {
    padding: 12px 8px;
  }
  
  .stat-icon {
    font-size: 18px;
    margin-bottom: 4px;
  }
  
  .stat-label {
    font-size: 10px;
  }
  
  .stat-value {
    font-size: 16px;
  }
  
  .table-section {
    margin-bottom: 10px;
  }
  
  .table-header {
    padding: 10px;
    font-size: 11px;
  }
  
  .table-row {
    padding: 10px;
    font-size: 12px;
  }
  
  .table-col {
    padding: 0 2px;
  }
  
  .table-col.time {
    font-size: 10px;
    text-align: left;
    padding-left: 8px;
  }
  
  .table-col.symbol,
  .table-col.direction,
  .table-col.price,
  .table-col.volume {
    font-size: 11px;
  }
  
  .table-col.profit.profit,
  .table-col.profit.loss {
    font-size: 12px;
  }
  
  .pagination-section {
    padding: 10px;
  }
}
</style>