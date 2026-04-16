<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed, watch, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { showToast, Popup } from 'vant'
import { getTradingRecords, getTradingStatistics, exportTradingRecords, cancelOrder } from '../api/tradingRecord'
import { useAccountStore } from '../stores/account'
import TradingStatsCard from '../components/TradingStatsCard.vue'
import LoadingComponent from '../components/LoadingComponent.vue'

const router = useRouter()
const accountStore = useAccountStore()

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

// 分页数据
const currentPage = ref(1)
const pageSize = ref(10)
const totalRecords = ref(0)

// 列表元素引用
const recordsListRef = ref<HTMLElement | null>(null)

// 加载状态管理
const loadingState = ref({
  records: false,       // 交易记录加载状态
  statistics: false,    // 统计数据加载状态
  export: false,        // 导出加载状态
  page: true,           // 页面加载状态
  refreshing: false,    // 下拉刷新状态
  loadingMore: false,   // 上拉加载状态
  canLoadMore: true     // 是否可以加载更多
})

// 别名，保持兼容性
const loading = computed(() => loadingState.value.records)
const statsLoading = computed(() => loadingState.value.statistics)
const exportLoading = computed(() => loadingState.value.export)
const pageLoading = computed(() => loadingState.value.page)
const isRefreshing = computed(() => loadingState.value.refreshing)
const isLoadingMore = computed(() => loadingState.value.loadingMore)
const canLoadMore = computed(() => loadingState.value.canLoadMore)

// 触摸事件状态
const touchStartY = ref(0)
const touchEndY = ref(0)
const pullDistance = ref(0)
const isPulling = ref(false)

// 撤单相关状态
const cancelLoading = ref(false)
const cancelDialogVisible = ref(false)
const orderToCancel = ref(null)

// 格式化日期，只显示月-日
function formatDate(dateString: string): string {
  const dateOnly = dateString.split(' ')[0]
  const date = dateOnly.split('-')
  if (date.length === 3) {
    return `${date[1]}-${date[2]}`
  }
  return dateString
}





// 检测是否为iPhone 13或类似屏幕尺寸
const isIPhone13 = computed(() => {
  return window.innerWidth <= 390 && window.innerHeight <= 844
})

// 加载交易记录
async function loadTradingRecords(isRefresh = false, isLoadMore = false) {
  // 仅在开发环境输出日志
  if (import.meta.env.DEV) {
    console.log('加载交易记录:', {
      isRefresh,
      isLoadMore,
      currentPage: currentPage.value,
      pageSize: pageSize.value,
      timeRange: timeRange.value
    })
  }
  
  if (isLoadMore) {
    loadingState.value.loadingMore = true
  } else if (isRefresh) {
    loadingState.value.refreshing = true
  } else {
    loadingState.value.records = true
  }
  
  try {
    const page = isLoadMore ? currentPage.value + 1 : 1
    
    if (import.meta.env.DEV) {
      console.log('请求页码:', page)
    }
    
    const response = await getTradingRecords(
      timeRange.value,
      undefined,
      page,
      pageSize.value
    )
    
    if (import.meta.env.DEV) {
      console.log('响应数据:', response)
    }
    
    if (isLoadMore) {
      // 加载更多时追加数据，过滤掉已过期的订单
      if (import.meta.env.DEV) {
        console.log('追加数据，当前长度:', tradeRecords.value.length, '新增长度:', response.data.data.records.length)
      }
      const newRecords = response.data.data.records.filter(record => !record.is_expired)
      tradeRecords.value = [...tradeRecords.value, ...newRecords]
      currentPage.value++
      
      if (import.meta.env.DEV) {
        console.log('加载更多后页码:', currentPage.value)
      }
    } else {
      // 刷新或初始加载时替换数据，过滤掉已过期的订单
      if (import.meta.env.DEV) {
        console.log('替换数据，新长度:', response.data.data.records.length)
      }
      tradeRecords.value = response.data.data.records.filter(record => !record.is_expired)
      currentPage.value = 1
      
      if (import.meta.env.DEV) {
        console.log('初始加载后页码:', currentPage.value)
      }
    }
    
    totalRecords.value = response.data.data.total
    
    if (import.meta.env.DEV) {
      console.log('总记录数:', totalRecords.value)
    }
    
    // 检查是否还有更多数据
    const hasMore = tradeRecords.value.length < totalRecords.value
    loadingState.value.canLoadMore = hasMore
    
    if (import.meta.env.DEV) {
      console.log('是否还有更多数据:', hasMore)
    }
  } catch (error) {
    if (import.meta.env.DEV) {
      console.error('获取交易记录失败:', error)
    }
    showToast('网络错误，请稍后重试')
  } finally {
    loadingState.value.records = false
    loadingState.value.refreshing = false
    loadingState.value.loadingMore = false
    
    if (import.meta.env.DEV) {
      console.log('finally 块执行，records loading:', loadingState.value.records, 'statistics loading:', loadingState.value.statistics)
    }
    
    if (!loadingState.value.records && !loadingState.value.statistics) {
      loadingState.value.page = false
      
      if (import.meta.env.DEV) {
        console.log('设置 page loading = false')
      }
    }
  }
}

// 加载统计数据
async function loadStatistics() {
  loadingState.value.statistics = true
  
  if (import.meta.env.DEV) {
    console.log('开始加载统计数据')
  }
  
  try {
    const response = await getTradingStatistics(
      timeRange.value,
      undefined
    )
    
    if (import.meta.env.DEV) {
      console.log('统计数据响应:', response)
    }
    
    statisticsData.value = response.data.data
  } catch (error) {
    if (import.meta.env.DEV) {
      console.error('获取统计数据失败:', error)
    }
  } finally {
    loadingState.value.statistics = false
    
    if (import.meta.env.DEV) {
      console.log('finally 块执行，records loading:', loadingState.value.records, 'statistics loading:', loadingState.value.statistics)
    }
    
    if (!loadingState.value.records && !loadingState.value.statistics) {
      loadingState.value.page = false
      
      if (import.meta.env.DEV) {
        console.log('设置 page loading = false')
      }
    }
  }
}



// 导出功能
async function exportToCSV() {
  if (tradeRecords.value.length === 0) {
    showToast('暂无交易记录，无法导出')
    return
  }
  
  loadingState.value.export = true
  try {
    const response = await exportTradingRecords(timeRange.value)
    
    if (response.status === 200) {
      const blob = new Blob([response.data], { type: 'text/csv;charset=utf-8;' })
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
    } else {
      showToast('导出失败，请稍后重试')
    }
  } catch (error) {
    if (import.meta.env.DEV) {
      console.error('导出交易记录失败:', error)
    }
    showToast('导出失败，请稍后重试')
  } finally {
    loadingState.value.export = false
  }
}



// 下拉刷新处理
function handleTouchStart(e: TouchEvent) {
  if (recordsListRef.value && recordsListRef.value.scrollTop === 0) {
    touchStartY.value = e.touches[0].clientY
    isPulling.value = true
  }
}

function handleTouchMove(e: TouchEvent) {
  if (!isPulling.value) return
  
  touchEndY.value = e.touches[0].clientY
  pullDistance.value = Math.max(0, touchEndY.value - touchStartY.value) * 0.5
  
  if (pullDistance.value > 80) {
    pullDistance.value = 80
  }
}

async function handleTouchEnd() {
  if (isPulling.value && pullDistance.value > 50) {
    // 触发刷新
    await loadTradingRecords(true, false)
  }
  pullDistance.value = 0
  isPulling.value = false
}

// 上拉加载更多
function handleScroll() {
  if (import.meta.env.DEV) {
    console.log('handleScroll 被调用')
  }
  
  if (!recordsListRef.value) {
    if (import.meta.env.DEV) {
      console.log('未找到 records-list 元素')
    }
    return
  }
  
  if (import.meta.env.DEV) {
    console.log('records-list 元素存在:', recordsListRef.value)
    console.log('isLoadingMore:', isLoadingMore.value)
    console.log('canLoadMore:', canLoadMore.value)
  }
  
  if (isLoadingMore.value) {
    if (import.meta.env.DEV) {
      console.log('正在加载中，跳过')
    }
    return
  }
  
  if (!canLoadMore.value) {
    if (import.meta.env.DEV) {
      console.log('没有更多数据，跳过')
    }
    return
  }
  
  const { scrollTop, scrollHeight, clientHeight } = recordsListRef.value
  
  if (import.meta.env.DEV) {
    console.log('滚动事件触发:', {
      scrollTop,
      scrollHeight,
      clientHeight,
      condition: scrollTop + clientHeight >= scrollHeight - 50,
      isLoadingMore: isLoadingMore.value,
      canLoadMore: canLoadMore.value
    })
  }
  
  if (scrollTop + clientHeight >= scrollHeight - 50) {
    if (import.meta.env.DEV) {
      console.log('触发加载更多，当前页码:', currentPage.value)
    }
    loadTradingRecords(false, true)
  }
}

// 监听筛选条件变化
watch([timeRange], async () => {
  currentPage.value = 1
  loadingState.value.canLoadMore = true
  loadingState.value.page = true
  try {
    // 串行加载数据
    await loadTradingRecords()
    await loadStatistics()
  } catch (error) {
    if (import.meta.env.DEV) {
      console.error('加载数据失败:', error)
    }
    showToast('网络错误，请稍后重试')
  } finally {
    // 确保页面加载状态为 false
    loadingState.value.page = false
    
    if (import.meta.env.DEV) {
      console.log('设置 page loading = false')
    }
  }
})

onMounted(async () => {
  try {
    // 串行加载数据
    await loadTradingRecords()
    await loadStatistics()
  } finally {
    // 确保页面加载状态为 false
    pageLoading.value = false
  }
  
  if (import.meta.env.DEV) {
    console.log('组件已挂载，recordsListRef:', recordsListRef.value)
  }
})

onUnmounted(() => {
  if (import.meta.env.DEV) {
    console.log('组件已卸载')
  }
})

// 打开撤单确认对话框
function openCancelDialog(order) {
  orderToCancel.value = order
  cancelDialogVisible.value = true
}

// 执行撤单
async function confirmCancel() {
  if (!orderToCancel.value) return
  
  cancelLoading.value = true
  try {
    const response = await cancelOrder(orderToCancel.value.order_id)
    if (response.data.code === 0) {
      showToast('撤单成功')
      // 刷新交易记录
      await loadTradingRecords(true)
    } else {
      showToast(response.data.msg || '撤单失败')
    }
  } catch (error) {
    if (import.meta.env.DEV) {
      console.error('撤单失败:', error)
    }
    showToast('网络错误，请稍后重试')
  } finally {
    cancelLoading.value = false
    cancelDialogVisible.value = false
    orderToCancel.value = null
  }
}

// 按订单ID平仓
function closePositionByOrder(record) {
  // 跳转到首页并传递订单信息
  router.push({
    path: '/',
    query: {
      action: 'close',
      order_id: record.order_id,
      symbol: record.symbol,
      direction: record.direction === 'buy' ? 'long' : 'short',
      volume: record.volume
    }
  })
}
</script>

<template>
  <div class="page">
    <!-- 全局加载状态 -->
    <LoadingComponent v-if="pageLoading" text="加载交易记录..." />
    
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
        <span v-else class="loading-spinner-sm"></span>
      </span>
    </div>

    <!-- 时间范围 -->
    <div class="filter-card">
      <div class="filter-header">
        <span class="filter-title">时间范围</span>
      </div>
      <div class="filter-content">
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
    </div>

    <!-- 统计信息卡片 -->
    <TradingStatsCard
      :total-trades="statisticsData.totalTrades"
      :win-rate="statisticsData.winRate"
      :total-profit="statisticsData.totalProfit"
    />

    <!-- 交易记录列表 -->
    <div class="records-card">
      <div class="records-header">
        <span class="records-title">交易记录</span>
        <span v-if="tradeRecords.length > 0" class="records-count">{{ totalRecords }} 条</span>
      </div>
      <div class="records-content">
        <div v-if="loading" class="loading-state">
          <div class="loading-spinner"></div>
          <div class="loading-text">正在加载交易记录...</div>
        </div>
        <div v-else-if="tradeRecords.length === 0" class="empty-state">
          <div class="empty-icon">📋</div>
          <div class="empty-text" v-if="timeRange === 'today'">今日暂无交易记录</div>
          <div class="empty-text" v-else-if="timeRange === 'week'">本周暂无交易记录</div>
          <div class="empty-text" v-else-if="timeRange === 'month'">本月暂无交易记录</div>
          <div class="empty-text" v-else>暂无交易记录</div>
          <div class="empty-subtext" v-if="timeRange === 'today'">您可以查看其他时间范围的交易记录</div>
          <div class="empty-subtext" v-else>开始您的第一笔交易吧</div>
          <div class="empty-actions" v-if="timeRange === 'today'">
            <button class="action-btn" @click="timeRange = 'week'">查看本周交易</button>
            <button class="action-btn" @click="timeRange = 'month'">查看本月交易</button>
          </div>
        </div>
        <div v-else
          ref="recordsListRef"
          class="records-list"
          @touchstart="handleTouchStart"
          @touchmove="handleTouchMove"
          @touchend="handleTouchEnd"
          @scroll="handleScroll"
        >
          <!-- 下拉刷新指示器 -->
          <div class="refresh-indicator" :style="{ height: pullDistance + 'px' }">
            <div v-if="isRefreshing" class="refresh-spinner">
            <div class="loading-spinner-sm"></div>
            <div class="refresh-text">刷新中...</div>
          </div>
            <div v-else-if="isPulling" class="pull-indicator">
              <div class="pull-arrow" :class="{ 'active': pullDistance > 50 }"></div>
              <div class="pull-text">{{ pullDistance > 50 ? '释放刷新' : '下拉刷新' }}</div>
            </div>
          </div>
          
          <div 
            v-for="record in tradeRecords" 
            :key="record.id"
            class="record-item"
          >
            <div class="record-header">
              <div class="record-info">
                <span class="record-symbol">{{ record.symbol }}</span>
                <span class="record-time">{{ formatDate(record.time) }}</span>
              </div>
              <span class="record-direction" :class="record.direction">
                {{ record.direction === 'buy' ? '买入' : '卖出' }}
              </span>
            </div>
            <div class="record-body">
              <div class="record-detail">
                <span class="detail-label">价格</span>
                <span class="detail-value">{{ record.price.toLocaleString() }}</span>
              </div>
              <div class="record-detail">
                <span class="detail-label">数量</span>
                <span class="detail-value">{{ record.volume }}</span>
              </div>
              <div class="record-detail">
                <span class="detail-label">盈亏</span>
                <span class="detail-value" :class="{ profit: record.profit > 0, loss: record.profit < 0 }">
                  {{ record.profit > 0 ? '+' : '' }}{{ record.profit.toLocaleString() }}
                </span>
              </div>
            </div>
            <div class="record-footer">
              <div class="status-container">
                <span class="record-status" :class="{ 'expired': record.is_expired }">{{ record.status === 'completed' ? '已成交' : record.is_expired ? '已过期' : '未成交' }}</span>
              </div>
              <div class="record-actions">
                <button 
                  v-if="['pending', 'submitted', 'partial_filled'].includes(record.status) && !record.is_expired" 
                  class="action-btn cancel-btn" 
                  :disabled="cancelLoading"
                  @click="openCancelDialog(record)"
                >
                  撤单
                </button>
                <button 
                  v-if="record.status === 'completed' && record.offset === 'OPEN'" 
                  class="action-btn close-btn" 
                  @click="closePositionByOrder(record)"
                >
                  平仓
                </button>
              </div>
            </div>
          </div>
          
          <!-- 上拉加载更多指示器 -->
          <div v-if="isLoadingMore" class="loading-more">
            <div class="loading-spinner-sm"></div>
            <div class="loading-more-text">加载中...</div>
          </div>
          
          <!-- 没有更多数据 -->
          <div v-else-if="!canLoadMore && tradeRecords.length > 0" class="no-more">
            <div class="no-more-text">已加载全部数据</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 撤单确认对话框 -->
    <Popup v-model:show="cancelDialogVisible" position="center" :round="true" class="cancel-dialog">
      <div class="dialog-content">
        <div class="dialog-title">确认撤单</div>
        <div class="dialog-message">
          确定要撤销订单 <span class="order-id">{{ orderToCancel?.order_id }}</span> 吗？
        </div>
        <div class="dialog-actions">
          <button class="btn-cancel" @click="cancelDialogVisible = false">取消</button>
          <button class="btn-confirm" @click="confirmCancel" :disabled="cancelLoading">
            <span v-if="!cancelLoading">确认撤单</span>
            <span v-else class="loading-spinner-sm"></span>
          </button>
        </div>
      </div>
    </Popup>
  </div>
</template>

<style scoped>
/* 头部样式 - 与其他页面保持一致 */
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
  box-sizing: border-box;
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

.header-icon.loading {
  pointer-events: none;
  opacity: 0.7;
}



/* 页面内容 */
.page {
  min-height: 100%;
  padding: 12px 12px calc(60px + var(--safe-area-inset-bottom, 0px));
  background: #ffffff;
  font-family: var(--font-family);
  box-sizing: border-box;
  transition: all 0.3s ease;
  overflow: hidden;
}

/* 卡片基础样式 */
.filter-card, .records-card {
  background: #ffffff;
  border-radius: 12px;
  border: 1px solid #e5e7eb;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
  transition: all 0.2s ease;
  overflow: hidden;
  margin-bottom: 12px;
  padding: 0;
}

.filter-card:hover,
.records-card:hover {
  box-shadow: 0 6px 16px rgba(0, 0, 0, 0.08);
  transform: translateY(-1px);
}

.filter-card:active,
.records-card:active {
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
  transform: translateY(0);
}

.records-card {
  margin-bottom: 0;
}

/* 卡片头部 */
.filter-header,
.records-header {
  padding: 16px;
  border-bottom: 1px solid var(--color-border-light);
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.filter-title,
.records-title {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.records-count {
  font-size: var(--font-size-sm);
  color: var(--color-text-muted);
  background: var(--color-bg-lighter);
  padding: 4px 12px;
  border-radius: var(--radius-full);
}



/* 筛选器内容 */
.filter-content {
  padding: 16px;
}

.filter-group {
  margin-bottom: 12px;
}

.filter-group:last-child {
  margin-bottom: 0;
}

.filter-label {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-secondary);
  margin-bottom: var(--space-sm);
  display: block;
}

.filter-options {
  display: flex;
  gap: var(--space-sm);
  flex-wrap: wrap;
}

.filter-btn {
  padding: var(--space-sm) var(--space-md);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-full);
  background: var(--color-bg-white);
  font-size: var(--font-size-sm);
  color: var(--color-text-light);
  cursor: pointer;
  transition: all var(--transition-normal);
  font-weight: var(--font-weight-medium);
}

.filter-btn:hover {
  background: var(--color-bg-lighter);
  border-color: var(--color-primary-light);
  color: var(--color-primary);
}

.filter-btn:active {
  transform: scale(0.95);
}

.filter-btn.active {
  background: var(--color-primary);
  color: var(--color-bg-white);
  border-color: var(--color-primary);
  box-shadow: 0 2px 8px rgba(37, 99, 235, 0.25);
}

/* 交易记录内容 */
.records-content {
  min-height: 200px;
}

.records-list {
  max-height: calc(100vh - 480px);
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  scroll-behavior: smooth;
  overscroll-behavior-y: contain;
  scrollbar-width: thin;
  scrollbar-color: rgba(193, 193, 193, 0.5) rgba(241, 241, 241, 0.5);
}

/* 隐藏移动设备上的滚动条，但保留滚动功能 */
@media screen and (max-width: 768px) {
  .records-list {
    scrollbar-width: none;
    -ms-overflow-style: none;
  }
  
  .records-list::-webkit-scrollbar {
    display: none;
  }
}

/* 桌面设备上的滚动条样式 */
@media screen and (min-width: 769px) {
  .records-list::-webkit-scrollbar {
    width: 6px;
  }
  
  .records-list::-webkit-scrollbar-track {
    background: rgba(241, 241, 241, 0.8);
    border-radius: 3px;
  }
  
  .records-list::-webkit-scrollbar-thumb {
    background: rgba(193, 193, 193, 0.6);
    border-radius: 3px;
  }
  
  .records-list::-webkit-scrollbar-thumb:hover {
    background: rgba(161, 161, 161, 0.8);
  }
}

/* iPhone 适配 - 基于屏幕尺寸的响应式调整 */
@media only screen and (max-width: 393px) {
  .records-list {
    max-height: calc(100vh - 460px);
  }
}

/* 小屏幕iPhone适配 */
@media only screen and (max-width: 375px) {
  .records-list {
    max-height: calc(100vh - 450px);
  }
}

/* 大屏幕iPhone适配 */
@media only screen and (min-width: 394px) and (max-width: 428px) {
  .records-list {
    max-height: calc(100vh - 470px);
  }
}

/* 横屏适配 */
@media only screen and (orientation: landscape) {
  .records-list {
    max-height: calc(100vh - 380px);
  }
  
  /* 横屏时也隐藏滚动条 */
  .records-list {
    scrollbar-width: none;
    -ms-overflow-style: none;
  }
  
  .records-list::-webkit-scrollbar {
    display: none;
  }
}

.record-item {
  padding: 10px 12px;
  border-bottom: 1px solid var(--color-border-light);
  transition: all var(--transition-normal);
}

.record-item:last-child {
  border-bottom: none;
}

.record-item:hover {
  background: var(--color-bg-lighter);
}

.record-item:active {
  background: var(--color-border);
  transform: translateY(-1px);
}

.record-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 6px;
}

.record-info {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 8px;
}

.record-symbol {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.record-time {
  font-size: 11px;
  color: var(--color-text-muted);
}

.record-direction {
  font-size: 11px;
  font-weight: var(--font-weight-semibold);
  padding: 2px 8px;
  border-radius: var(--radius-full);
}

.record-direction.buy {
  background: rgba(239, 68, 68, 0.1);
  color: var(--color-danger);
}

.record-direction.sell {
  background: rgba(16, 185, 129, 0.1);
  color: var(--color-success);
}

.record-body {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 4px;
  margin-bottom: 4px;
}

.record-detail {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 2px;
  flex: 1;
}

.record-detail:first-child {
  justify-content: flex-start;
}

.record-detail:nth-child(2) {
  justify-content: center;
  gap: 4px;
}

.record-detail:last-child {
  justify-content: flex-end;
}

.detail-label {
  font-size: 11px;
  color: var(--color-text-muted);
  font-weight: var(--font-weight-medium);
}

.detail-value {
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.detail-value.profit {
  color: var(--color-danger);
}

.detail-value.loss {
  color: var(--color-success);
}

.record-footer {
  display: flex;
  justify-content: flex-end;
}

.record-status {
  font-size: 10px;
  color: var(--color-text-muted);
  background: var(--color-bg-lighter);
  padding: 1px 6px;
  border-radius: var(--radius-full);
}

.record-status.expired {
  background: rgba(107, 114, 128, 0.1);
  color: #6b7280;
  font-weight: var(--font-weight-semibold);
}

.status-container {
  display: flex;
  align-items: center;
  margin-right: 8px;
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
  margin-bottom: var(--space-md);
}

.page-loading-text {
  font-size: var(--font-size-sm);
  color: var(--color-text-light);
  font-weight: var(--font-weight-medium);
}

/* 加载状态 */
.loading-state {
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  padding: 60px 20px;
  color: var(--color-text-light);
}

.loading-spinner {
  margin-bottom: var(--space-md);
}

.loading-text {
  font-size: var(--font-size-sm);
  color: var(--color-text-light);
}

/* 空状态 */
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 60px 20px;
  color: var(--color-text-muted);
  text-align: center;
}

.empty-icon {
  font-size: 56px;
  margin-bottom: var(--space-md);
  opacity: 0.6;
}

.empty-text {
  font-size: var(--font-size-md);
  color: var(--color-text-secondary);
  margin-bottom: var(--space-xs);
  font-weight: var(--font-weight-medium);
}

.empty-subtext {
  font-size: var(--font-size-sm);
  color: var(--color-text-muted);
  line-height: 1.4;
  margin-bottom: var(--space-lg);
}

.empty-actions {
  display: flex;
  gap: var(--space-sm);
}

.action-btn {
  padding: var(--space-sm) var(--space-md);
  border: 1px solid var(--color-primary);
  border-radius: var(--radius-full);
  background: var(--color-bg-white);
  color: var(--color-primary);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  cursor: pointer;
  transition: all var(--transition-normal);
}

.action-btn:hover {
  background: var(--color-primary);
  color: var(--color-bg-white);
  box-shadow: 0 2px 8px rgba(37, 99, 235, 0.3);
}

.action-btn:active {
  transform: scale(0.95);
}

/* 下拉刷新 */
.refresh-indicator {
  height: 0;
  overflow: hidden;
  display: flex;
  justify-content: center;
  align-items: center;
  transition: height 0.3s ease;
  background: #f8fafc;
  border-bottom: 1px solid var(--color-border-light);
}

.refresh-spinner {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
  padding: 16px;
}

.pull-indicator {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 12px 16px;
  background: var(--color-bg-lighter);
  border-radius: 8px;
  margin: 0 8px 8px;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.04);
  transition: all 0.3s ease;
}

.pull-arrow {
  width: 20px;
  height: 20px;
  border: 2px solid var(--color-primary);
  border-left: none;
  border-bottom: none;
  transform: rotate(-45deg);
  transition: all 0.3s ease;
  opacity: 0.7;
}

.pull-arrow.active {
  transform: rotate(135deg);
  opacity: 1;
  border-color: var(--color-primary);
  animation: pulse 1s ease-in-out infinite;
}

@keyframes pulse {
  0% {
    transform: rotate(135deg) scale(1);
  }
  50% {
    transform: rotate(135deg) scale(1.05);
  }
  100% {
    transform: rotate(135deg) scale(1);
  }
}

.pull-text {
  font-size: var(--font-size-xs);
  color: var(--color-text-muted);
  font-weight: var(--font-weight-medium);
  transition: all 0.3s ease;
}

.pull-arrow.active + .pull-text {
  color: var(--color-primary);
  font-weight: var(--font-weight-semibold);
}

.refresh-text {
  font-size: var(--font-size-sm);
  color: var(--color-primary);
  font-weight: var(--font-weight-medium);
}



/* 上拉加载更多 */
.loading-more {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 16px;
  background: #f8fafc;
  border-top: 1px solid var(--color-border-light);
}

.loading-more-text {
  font-size: var(--font-size-sm);
  color: var(--color-text-muted);
}

.no-more {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 12px;
  background: transparent;
  border-top: 1px solid var(--color-border-light);
  margin-top: 8px;
  border-radius: 0 0 12px 12px;
}

.no-more-text {
  font-size: var(--font-size-xs);
  color: var(--color-text-muted);
  font-weight: var(--font-weight-medium);
  background: var(--color-bg-lighter);
  padding: 4px 12px;
  border-radius: var(--radius-full);
  transition: all var(--transition-normal);
}

.no-more-text:hover {
  background: var(--color-bg-light);
  color: var(--color-text-secondary);
}



/* Safari specific styles */
@media screen and (-webkit-min-device-pixel-ratio: 0) {
  .header-icon,
  .filter-btn,
  .action-btn,
  .record-item {
    -webkit-tap-highlight-color: transparent;
  }
  
  .records-list {
    -webkit-overflow-scrolling: touch;
  }
  
  .header-title,
  .stat-value,
  .record-symbol {
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
  }
}

/* iPhone 13 specific adjustments */
@media screen and (max-width: 390px) {
  .header {
    padding: 12px 16px;
    padding-top: calc(12px + env(safe-area-inset-top, 0px));
  }

  .header-title {
    font-size: var(--font-size-xl);
  }
  
  .header-icon {
    width: 40px;
    height: 40px;
  }
  
  .page {
    padding: var(--space-md);
  }
  
  .filter-header,
  .records-header {
    padding: var(--space-md);
  }
  
  .filter-content {
    padding: var(--space-md);
  }
  
  .filter-btn {
    padding: 6px 12px;
    font-size: var(--font-size-xs);
  }
  
  .record-item {
    padding: 8px 12px;
  }
  
  .record-header {
    margin-bottom: 4px;
  }
  
  .record-info {
    gap: 6px;
  }
  
  .record-symbol {
    font-size: var(--font-size-sm);
  }
  
  .record-time {
    font-size: 10px;
  }
  
  .record-direction {
    font-size: 10px;
    padding: 2px 6px;
  }
  
  .record-body {
    gap: 6px;
    margin-bottom: 2px;
  }
  
  .record-detail {
    flex-direction: row;
    justify-content: space-between;
    gap: 3px;
  }
  
  .detail-label {
    font-size: 10px;
  }
  
  .detail-value {
    font-size: var(--font-size-sm);
  }
  
  .record-status {
    font-size: 9px;
    padding: 1px 4px;
  }
  
  .empty-icon {
    font-size: 48px;
  }
  
  .empty-text {
    font-size: var(--font-size-sm);
  }
  

}

/* 横屏模式 */
@media screen and (orientation: landscape) {
  .records-list {
    max-height: 200px;
  }
  
  .empty-state {
    padding: 40px 20px;
  }
  

}

/* 撤单按钮 */
.cancel-btn {
  font-size: 10px;
  color: var(--color-primary);
  background: rgba(37, 99, 235, 0.1);
  padding: 2px 6px;
  border-radius: var(--radius-full);
  cursor: pointer;
  transition: all var(--transition-normal);
  margin-left: 8px;
  border: none;
  outline: none;
}

.cancel-btn:hover {
  background: rgba(37, 99, 235, 0.2);
  color: var(--color-primary-dark);
}

.cancel-btn:active {
  transform: scale(0.95);
}

.cancel-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  background: rgba(37, 99, 235, 0.05);
}

/* 撤单对话框 */
.cancel-dialog {
  width: 80%;
  max-width: 300px;
  background: #ffffff;
  border-radius: 12px;
  padding: 20px;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.15);
}

.dialog-content {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.dialog-title {
  font-size: var(--font-size-lg);
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
  margin-bottom: 16px;
}

.dialog-message {
  font-size: var(--font-size-sm);
  color: var(--color-text-secondary);
  text-align: center;
  margin-bottom: 24px;
  line-height: 1.4;
}

.order-id {
  font-weight: var(--font-weight-semibold);
  color: var(--color-primary);
}

.dialog-actions {
  display: flex;
  gap: 12px;
  width: 100%;
  justify-content: center;
}

.btn-cancel,
.btn-confirm {
  padding: 8px 24px;
  border-radius: var(--radius-full);
  font-size: var(--font-size-sm);
  font-weight: var(--font-weight-medium);
  cursor: pointer;
  transition: all var(--transition-normal);
  border: none;
  outline: none;
}

.btn-cancel {
  background: var(--color-bg-lighter);
  color: var(--color-text-secondary);
  border: 1px solid var(--color-border);
}

.btn-cancel:hover {
  background: var(--color-bg-light);
}

.btn-confirm {
  background: var(--color-primary);
  color: var(--color-bg-white);
  border: 1px solid var(--color-primary);
}

.btn-confirm:hover {
  background: var(--color-primary-dark);
  box-shadow: 0 2px 8px rgba(37, 99, 235, 0.3);
}

.btn-confirm:disabled {
  background: var(--color-primary-light);
  cursor: not-allowed;
  opacity: 0.7;
}
</style>
