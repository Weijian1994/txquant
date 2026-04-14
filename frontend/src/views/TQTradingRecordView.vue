<script setup lang="ts">
import { ref, onMounted, onUnmounted, computed, watch, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { showToast, Popup } from 'vant'
import { getTrades, getOrders, cancelOrder, type Trade, type Order } from '../api/tradingRecord'
import { useAccountStore } from '../stores/account'
import LoadingComponent from '../components/LoadingComponent.vue'
import TradingStatsCard from '../components/TradingStatsCard.vue'

const router = useRouter()
const accountStore = useAccountStore()

// 激活的标签页
const activeTab = ref('trades')

// 交易数据
const trades = ref<Trade[]>([])
const orders = ref<Order[]>([])

// 统计数据
const statisticsData = ref({
  totalTrades: 0,
  winRate: 0,
  totalProfit: 0
})

const tradesError = ref('')
const ordersError = ref('')

// 筛选条件
const timeRange = ref('all')
const status = ref('ALIVE')

// 分页数据
const currentPage = ref(1)
const pageSize = ref(10)
const totalRecords = ref(0)

// 列表元素引用
const recordsListRef = ref<HTMLElement | null>(null)

// 加载状态管理
const loadingState = ref({
  trades: false,       // 成交记录加载状态
  orders: false,       // 委托单记录加载状态
  page: true,          // 页面加载状态
  refreshing: false,   // 下拉刷新状态
  loadingMore: false,  // 上拉加载状态
  canLoadMore: true,   // 是否可以加载更多
  export: false        // 导出加载状态
})

// 别名，保持兼容性
const loading = computed(() => activeTab.value === 'trades' ? loadingState.value.trades : loadingState.value.orders)
const pageLoading = computed(() => loadingState.value.page)
const isRefreshing = computed(() => loadingState.value.refreshing)
const isLoadingMore = computed(() => loadingState.value.loadingMore)
const canLoadMore = computed(() => loadingState.value.canLoadMore)
const exportLoading = computed(() => loadingState.value.export)

// 是否存在任何交易记录
const hasAnyTrades = computed(() => statisticsData.value.totalTrades > 0)

// 列表是否超出一屏
const isListOverflow = ref(false)

// 检查列表是否超出一屏
function checkListOverflow() {
  if (recordsListRef.value) {
    const listHeight = recordsListRef.value.scrollHeight
    const containerHeight = recordsListRef.value.clientHeight
    isListOverflow.value = listHeight > containerHeight
  }
}

// 监听数据变化，检查列表是否超出一屏
watch([trades, orders], () => {
  nextTick(() => {
    checkListOverflow()
  })
}, { deep: true })

// 监听标签页变化，检查列表是否超出一屏
watch(activeTab, () => {
  nextTick(() => {
    checkListOverflow()
  })
})

// 触摸事件状态
const touchStartY = ref(0)
const touchEndY = ref(0)
const pullDistance = ref(0)
const isPulling = ref(false)

// 撤单相关状态
const cancelLoading = ref(false)
const cancelDialogVisible = ref(false)
const orderToCancel = ref<Order | null>(null)

// 批量操作相关状态
const selectedOrders = ref<Order[]>([])
const batchCancelDialogVisible = ref(false)

// 格式化日期，只显示月-日
function formatDate(dateString: string): string {
  const dateOnly = dateString.split(' ')[0]
  const date = dateOnly.split('-')
  if (date.length === 3) {
    return `${date[1]}-${date[2]}`
  }
  return dateString
}

// 处理品种名称，移除交易所前缀
function formatSymbol(symbol: string): string {
  // 移除常见的交易所前缀，如 SHFE., CZCE., DCE., INE.
  return symbol.replace(/^(SHFE|CZCE|DCE|INE)\./, '')
}

// 检查订单是否可以撤单
function canCancelOrder(status: string): boolean {
  // 对状态为"ALIVE"的委托单显示并启用撤单功能（包括未成交和部分成交）
  return status === 'ALIVE'
}

// 检查订单是否已成交
function isOrderCompleted(status: string): boolean {
  // 检查订单是否已成交
  return status === 'FINISHED'
}

// 检查订单是否已撤单
function isOrderCancelled(status: string, volumeLeft: number): boolean {
  // 已撤单：status == "FINISHED" 且 volume_left > 0
  return status === 'FINISHED' && volumeLeft > 0
}

// 检查订单是否全部成交
function isOrderFullyExecuted(status: string, volumeLeft: number): boolean {
  // 全部成交：status == "FINISHED" 且 volume_left == 0
  return status === 'FINISHED' && volumeLeft === 0
}

// 检查订单是否部分成交
function isOrderPartiallyExecuted(status: string, volumeLeft: number, volumeOrign: number): boolean {
  // 部分成交：status == "ALIVE" 且 0 < volume_left < 总报单手数
  return status === 'ALIVE' && volumeLeft > 0 && volumeLeft < volumeOrign
}

// 检查订单是否未成交
function isOrderPending(status: string, volumeLeft: number, volumeOrign: number): boolean {
  // 未成交：status == "ALIVE" 且 volume_left == 总报单手数
  return status === 'ALIVE' && volumeLeft === volumeOrign
}

// 获取订单状态文本
function getOrderStatusText(order: Order): string {
  if (order.status === 'ALIVE') {
    if (order.volume_left === order.volume_orign) {
      return '未成交'
    } else if (order.volume_left > 0 && order.volume_left < order.volume_orign) {
      return '部分成交'
    }
  } else if (order.status === 'FINISHED') {
    if (order.volume_left === 0) {
      return '已成交'
    } else if (order.volume_left > 0) {
      return '已撤单'
    }
  }
  return '未知状态'
}

// 获取订单状态CSS类
function getOrderStatusClass(order: Order): string {
  if (order.status === 'ALIVE') {
    if (order.volume_left === order.volume_orign) {
      return 'alive'
    } else if (order.volume_left > 0 && order.volume_left < order.volume_orign) {
      return 'partial'
    }
  } else if (order.status === 'FINISHED') {
    if (order.volume_left === 0) {
      return 'finished'
    } else if (order.volume_left > 0) {
      return 'cancelled'
    }
  }
  return ''
}

// 检测是否为iPhone 13或类似屏幕尺寸
const isIPhone13 = computed(() => {
  return window.innerWidth <= 390 && window.innerHeight <= 844
})

// 加载成交记录
async function loadTrades(isRefresh = false, isLoadMore = false) {
  tradesError.value = ''
  if (isLoadMore) {
    loadingState.value.loadingMore = true
  } else if (isRefresh) {
    loadingState.value.refreshing = true
  } else {
    loadingState.value.trades = true
  }
  
  try {
    // 在开发环境下使用模拟数据
    if (import.meta.env.DEV) {
      // 模拟数据
      const mockData = {
        data: {
          code: 0,
          data: {
            trades: [
              {
                trade_id: 'trade_1',
                symbol: 'SHFE.cu2608',
                direction: 'BUY',
                offset: 'OPEN',
                price: 100870,
                volume: 1,
                trade_time: '2026-04-14 10:00:00',
                fee: 12.5,
                order_id: 'order_1'
              },
              {
                trade_id: 'trade_2',
                symbol: 'DCE.rb2605',
                direction: 'BUY',
                offset: 'OPEN',
                price: 3800,
                volume: 1,
                trade_time: '2026-04-14 10:05:00',
                fee: 5,
                order_id: 'order_2'
              },
              {
                trade_id: 'trade_3',
                symbol: 'SHFE.au2606',
                direction: 'SELL',
                offset: 'CLOSE',
                price: 45000,
                volume: 1,
                trade_time: '2026-04-14 10:10:00',
                fee: 20,
                order_id: 'order_3'
              },
              {
                trade_id: 'trade_4',
                symbol: 'CZCE.ma2607',
                direction: 'BUY',
                offset: 'OPEN',
                price: 2800,
                volume: 5,
                trade_time: '2026-04-14 10:15:00',
                fee: 15,
                order_id: 'order_4'
              },
              {
                trade_id: 'trade_5',
                symbol: 'SHFE.zn2609',
                direction: 'SELL',
                offset: 'CLOSE_TODAY',
                price: 22000,
                volume: 2,
                trade_time: '2026-04-14 10:20:00',
                fee: 8,
                order_id: 'order_5'
              }
            ],
            total: 5
          }
        }
      }
      
      // 检查响应数据是否存在
      if (mockData.data && mockData.data.code === 0 && mockData.data.data) {
        if (isLoadMore) {
          // 加载更多时追加数据
          trades.value = [...trades.value, ...(mockData.data.data.trades || [])]
          currentPage.value++
        } else {
          // 刷新或初始加载时替换数据
          trades.value = mockData.data.data.trades || []
          currentPage.value = 1
        }
        
        totalRecords.value = mockData.data.data.total || 0
        
        // 检查是否还有更多数据
        const hasMore = trades.value.length < totalRecords.value
        loadingState.value.canLoadMore = hasMore
      } else {
        tradesError.value = mockData.data?.msg || '获取成交记录失败'
        showToast(tradesError.value)
        trades.value = []
        totalRecords.value = 0
        loadingState.value.canLoadMore = false
      }
      
      console.log('使用模拟数据，总记录数:', totalRecords.value)
    } else {
      // 生产环境下使用真实 API
      // 计算时间范围
      let startTime: string | undefined
      let endTime: string | undefined
      const now = new Date()
      
      if (timeRange.value === 'today') {
        startTime = new Date(now.getFullYear(), now.getMonth(), now.getDate()).toISOString().replace('T', ' ').slice(0, 19)
        endTime = now.toISOString().replace('T', ' ').slice(0, 19)
      } else if (timeRange.value === 'week') {
        startTime = new Date(now.getTime() - 7 * 24 * 60 * 60 * 1000).toISOString().replace('T', ' ').slice(0, 19)
        endTime = now.toISOString().replace('T', ' ').slice(0, 19)
      } else if (timeRange.value === 'month') {
        startTime = new Date(now.getTime() - 30 * 24 * 60 * 60 * 1000).toISOString().replace('T', ' ').slice(0, 19)
        endTime = now.toISOString().replace('T', ' ').slice(0, 19)
      } else if (timeRange.value === 'all') {
        startTime = undefined
        endTime = undefined
      }
      
      const response = await getTrades(startTime, endTime)
      
      // 检查响应数据是否存在
      if (response.data && response.data.code === 0 && response.data.data) {
        if (isLoadMore) {
          // 加载更多时追加数据
          trades.value = [...trades.value, ...(response.data.data.trades || [])]
          currentPage.value++
        } else {
          // 刷新或初始加载时替换数据
          trades.value = response.data.data.trades || []
          currentPage.value = 1
        }
        
        totalRecords.value = response.data.data.total || 0
        
        // 检查是否还有更多数据
        const hasMore = trades.value.length < totalRecords.value
        loadingState.value.canLoadMore = hasMore
      } else {
        tradesError.value = response.data?.msg || '获取成交记录失败'
        showToast(tradesError.value)
        trades.value = []
        totalRecords.value = 0
        loadingState.value.canLoadMore = false
      }
    }
  } catch (error) {
    console.error('获取成交记录失败:', error)
    showToast('网络错误，请稍后重试')
  } finally {
    loadingState.value.trades = false
    loadingState.value.refreshing = false
    loadingState.value.loadingMore = false
    
    if (!loadingState.value.trades && !loadingState.value.orders) {
      loadingState.value.page = false
    }
  }
}

// 加载委托单记录
async function loadOrders(isRefresh = false, isLoadMore = false) {
  ordersError.value = ''
  if (isLoadMore) {
    loadingState.value.loadingMore = true
  } else if (isRefresh) {
    loadingState.value.refreshing = true
  } else {
    loadingState.value.orders = true
  }
  
  try {
    // 在开发环境下使用模拟数据
    if (import.meta.env.DEV) {
      // 模拟数据
      const mockData = {
        data: {
          code: 0,
          data: {
            orders: [
              {
                order_id: 'order_1',
                symbol: 'SHFE.cu2608',
                direction: 'BUY',
                offset: 'OPEN',
                limit_price: 100870,
                volume_orign: 1,
                volume_left: 1,
                status: 'ALIVE',
                insert_time: '2026-04-14 10:00:00',
                exchange_order_id: 'ex_1'
              },
              {
                order_id: 'order_2',
                symbol: 'DCE.rb2605',
                direction: 'BUY',
                offset: 'OPEN',
                limit_price: 3800,
                volume_orign: 1,
                volume_left: 1,
                status: 'FINISHED',
                insert_time: '2026-04-14 10:05:00',
                exchange_order_id: 'ex_2'
              },
              {
                order_id: 'order_3',
                symbol: 'SHFE.au2606',
                direction: 'SELL',
                offset: 'CLOSE',
                limit_price: 45000,
                volume_orign: 1,
                volume_left: 1,
                status: 'ALIVE',
                insert_time: '2026-04-14 10:10:00',
                exchange_order_id: 'ex_3'
              },
              {
                order_id: 'order_4',
                symbol: 'CZCE.ma2607',
                direction: 'BUY',
                offset: 'OPEN',
                limit_price: 2800,
                volume_orign: 5,
                volume_left: 5,
                status: 'FINISHED',
                insert_time: '2026-04-14 10:15:00',
                exchange_order_id: 'ex_4'
              },
              {
                order_id: 'order_5',
                symbol: 'DCE.i2609',
                direction: 'BUY',
                offset: 'OPEN',
                limit_price: 900,
                volume_orign: 3,
                volume_left: 1,
                status: 'PARTIAL',
                insert_time: '2026-04-14 10:20:00',
                exchange_order_id: 'ex_5'
              },
              {
                order_id: 'order_6',
                symbol: 'SHFE.ag2606',
                direction: 'SELL',
                offset: 'CLOSE',
                limit_price: 5200,
                volume_orign: 2,
                volume_left: 2,
                status: 'FINISHED',
                insert_time: '2026-04-14 10:25:00',
                exchange_order_id: 'ex_6'
              },
              {
                order_id: 'order_7',
                symbol: 'DCE.j2609',
                direction: 'BUY',
                offset: 'OPEN',
                limit_price: 1800,
                volume_orign: 10,
                volume_left: 10,
                status: 'FINISHED',
                insert_time: '2026-04-14 10:30:00',
                exchange_order_id: 'ex_7'
              },
              {
                order_id: 'order_8',
                symbol: 'CZCE.sr2607',
                direction: 'SELL',
                offset: 'CLOSE',
                limit_price: 6500,
                volume_orign: 5,
                volume_left: 5,
                status: 'FINISHED',
                insert_time: '2026-04-14 10:35:00',
                exchange_order_id: 'ex_8'
              }
            ]
          }
        }
      }
      
      // 检查响应数据是否存在
      if (mockData.data && mockData.data.code === 0 && mockData.data.data) {
        if (isLoadMore) {
          // 加载更多时追加数据，根据状态筛选
          const newOrders = (mockData.data.data.orders || []).filter(order => {
            // 根据状态筛选
            if (status.value === 'ALIVE') {
              // 未成交和部分成交：status == "ALIVE"
              return order.status === 'ALIVE'
            } else if (status.value === 'PARTIAL') {
              // 部分成交：status == "ALIVE" 且 0 < volume_left < 总报单手数
              return order.status === 'ALIVE' && order.volume_left > 0 && order.volume_left < order.volume_orign
            } else if (status.value === 'FINISHED') {
              // 已撤单：status == "FINISHED" 且 volume_left > 0
              return order.status === 'FINISHED' && order.volume_left > 0
            }
            return true
          })
          orders.value = [...orders.value, ...newOrders]
          currentPage.value++
        } else {
          // 刷新或初始加载时替换数据，根据状态筛选
          orders.value = (mockData.data.data.orders || []).filter(order => {
            // 根据状态筛选
            if (status.value === 'ALIVE') {
              // 未成交和部分成交：status == "ALIVE"
              return order.status === 'ALIVE'
            } else if (status.value === 'PARTIAL') {
              // 部分成交：status == "ALIVE" 且 0 < volume_left < 总报单手数
              return order.status === 'ALIVE' && order.volume_left > 0 && order.volume_left < order.volume_orign
            } else if (status.value === 'FINISHED') {
              // 已撤单：status == "FINISHED" 且 volume_left > 0
              return order.status === 'FINISHED' && order.volume_left > 0
            }
            return true
          })
          currentPage.value = 1
        }
        
        // 计算符合条件的记录数量
        totalRecords.value = (mockData.data.data.orders || []).filter(order => {
          // 根据状态筛选
          if (status.value === 'ALIVE') {
            // 未成交和部分成交：status == "ALIVE"
            return order.status === 'ALIVE'
          } else if (status.value === 'PARTIAL') {
            // 部分成交：status == "ALIVE" 且 0 < volume_left < 总报单手数
            return order.status === 'ALIVE' && order.volume_left > 0 && order.volume_left < order.volume_orign
          } else if (status.value === 'FINISHED') {
            // 已撤单：status == "FINISHED" 且 volume_left > 0
            return order.status === 'FINISHED' && order.volume_left > 0
          }
          return true
        }).length
        
        // 检查是否还有更多数据
        const hasMore = orders.value.length < totalRecords.value
        loadingState.value.canLoadMore = hasMore
      } else {
        ordersError.value = mockData.data?.msg || '获取委托单记录失败'
        showToast(ordersError.value)
        orders.value = []
        totalRecords.value = 0
        loadingState.value.canLoadMore = false
      }
      
      console.log('使用模拟数据，总记录数:', totalRecords.value)
    } else {
      // 生产环境下使用真实 API
      // 只获取未成交和已撤单的记录，已成交的记录在成交记录页面显示
      const response = await getOrders(undefined, undefined, status.value === '' ? '' : status.value)
      
      // 检查响应数据是否存在
      if (response.data && response.data.code === 0 && response.data.data) {
        if (isLoadMore) {
          // 加载更多时追加数据，根据状态筛选
          const newOrders = (response.data.data.orders || []).filter(order => {
            // 根据状态筛选
            if (status.value === 'ALIVE') {
              // 未成交和部分成交：status == "ALIVE"
              return order.status === 'ALIVE'
            } else if (status.value === 'PARTIAL') {
              // 部分成交：status == "ALIVE" 且 0 < volume_left < 总报单手数
              return order.status === 'ALIVE' && order.volume_left > 0 && order.volume_left < order.volume_orign
            } else if (status.value === 'FINISHED') {
              // 已撤单：status == "FINISHED" 且 volume_left > 0
              return order.status === 'FINISHED' && order.volume_left > 0
            }
            return true
          })
          orders.value = [...orders.value, ...newOrders]
          currentPage.value++
        } else {
          // 刷新或初始加载时替换数据，根据状态筛选
          orders.value = (response.data.data.orders || []).filter(order => {
            // 根据状态筛选
            if (status.value === 'ALIVE') {
              // 未成交和部分成交：status == "ALIVE"
              return order.status === 'ALIVE'
            } else if (status.value === 'PARTIAL') {
              // 部分成交：status == "ALIVE" 且 0 < volume_left < 总报单手数
              return order.status === 'ALIVE' && order.volume_left > 0 && order.volume_left < order.volume_orign
            } else if (status.value === 'FINISHED') {
              // 已撤单：status == "FINISHED" 且 volume_left > 0
              return order.status === 'FINISHED' && order.volume_left > 0
            }
            return true
          })
          currentPage.value = 1
        }
        
        // 计算符合条件的记录数量
        totalRecords.value = (response.data.data.orders || []).filter(order => {
          // 根据状态筛选
          if (status.value === 'ALIVE') {
            // 未成交和部分成交：status == "ALIVE"
            return order.status === 'ALIVE'
          } else if (status.value === 'PARTIAL') {
            // 部分成交：status == "ALIVE" 且 0 < volume_left < 总报单手数
            return order.status === 'ALIVE' && order.volume_left > 0 && order.volume_left < order.volume_orign
          } else if (status.value === 'FINISHED') {
            // 已撤单：status == "FINISHED" 且 volume_left > 0
            return order.status === 'FINISHED' && order.volume_left > 0
          }
          return true
        }).length
        
        // 检查是否还有更多数据
        const hasMore = orders.value.length < totalRecords.value
        loadingState.value.canLoadMore = hasMore
      } else {
        ordersError.value = response.data?.msg || '获取委托单记录失败'
        showToast(ordersError.value)
        orders.value = []
        totalRecords.value = 0
        loadingState.value.canLoadMore = false
      }
    }
  } catch (error) {
    console.error('获取委托单记录失败:', error)
    showToast('网络错误，请稍后重试')
  } finally {
    loadingState.value.orders = false
    loadingState.value.refreshing = false
    loadingState.value.loadingMore = false
    
    if (!loadingState.value.trades && !loadingState.value.orders) {
      loadingState.value.page = false
    }
  }
}

function refreshStatistics() {
  if (activeTab.value !== 'trades') {
    return
  }

  if (tradesError.value) {
    statisticsData.value = { totalTrades: 0, winRate: 0, totalProfit: 0 }
    return
  }

  statisticsData.value = {
    totalTrades: totalRecords.value || trades.value.length,
    winRate: 0,
    totalProfit: 0
  }
}

// 加载数据
async function loadData(isRefresh = false, isLoadMore = false) {
  if (activeTab.value === 'trades') {
    await loadTrades(isRefresh, isLoadMore)
  } else {
    await loadOrders(isRefresh, isLoadMore)
  }

  refreshStatistics()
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
    await loadData(true, false)
  }
  pullDistance.value = 0
  isPulling.value = false
}

// 上拉加载更多
function handleScroll() {
  if (!recordsListRef.value) {
    return
  }
  
  if (isLoadingMore.value) {
    return
  }
  
  if (!canLoadMore.value) {
    return
  }
  
  const { scrollTop, scrollHeight, clientHeight } = recordsListRef.value
  
  if (scrollTop + clientHeight >= scrollHeight - 50) {
    loadData(false, true)
  }
}

// 监听标签页变化
watch(activeTab, async () => {
  currentPage.value = 1
  loadingState.value.canLoadMore = true
  loadingState.value.page = true
  try {
    await loadData()
  } catch (error) {
    console.error('加载数据失败:', error)
    showToast('网络错误，请稍后重试')
  } finally {
    loadingState.value.page = false
  }
})

// 监听筛选条件变化
watch([timeRange, status], async () => {
  currentPage.value = 1
  loadingState.value.canLoadMore = true
  loadingState.value.page = true
  try {
    await loadData()
  } catch (error) {
    console.error('加载数据失败:', error)
    showToast('网络错误，请稍后重试')
  } finally {
    loadingState.value.page = false
  }
})

onMounted(async () => {
  try {
    await loadData()
  } finally {
    loadingState.value.page = false
  }
})

onUnmounted(() => {
  console.log('组件已卸载')
})

// 打开撤单确认对话框
function openCancelDialog(order: Order) {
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
      // 刷新委托单记录
      await loadData(true)
    } else {
      showToast(response.data.msg || '撤单失败')
    }
  } catch (error) {
    console.error('撤单失败:', error)
    showToast('网络错误，请稍后重试')
  } finally {
    cancelLoading.value = false
    cancelDialogVisible.value = false
    orderToCancel.value = null
  }
}

// 切换订单选择状态
function toggleOrderSelection(order: Order) {
  // 已撤单的订单不能被选择
  if (isOrderCancelled(order.status, order.volume_left)) {
    return
  }
  
  const index = selectedOrders.value.findIndex(o => o.order_id === order.order_id)
  if (index === -1) {
    selectedOrders.value.push(order)
  } else {
    selectedOrders.value.splice(index, 1)
  }
}

// 全选/取消全选
function toggleSelectAll() {
  // 只选择未成交和部分成交的订单，不选择已撤单的订单
  const selectableOrders = orders.value.filter(order => !isOrderCancelled(order.status, order.volume_left))
  
  if (selectedOrders.value.length === selectableOrders.length) {
    selectedOrders.value = []
  } else {
    selectedOrders.value = [...selectableOrders]
  }
}

// 打开批量撤单确认对话框
function openBatchCancelDialog() {
  if (selectedOrders.value.length === 0) {
    showToast('请选择要撤销的订单')
    return
  }
  batchCancelDialogVisible.value = true
}

// 执行批量撤单
async function confirmBatchCancel() {
  if (selectedOrders.value.length === 0) return
  
  cancelLoading.value = true
  try {
    let successCount = 0
    let failureCount = 0
    
    for (const order of selectedOrders.value) {
      try {
        const response = await cancelOrder(order.order_id)
        if (response.data.code === 0) {
          successCount++
        } else {
          failureCount++
        }
      } catch (error) {
        failureCount++
      }
    }
    
    if (successCount > 0) {
      showToast(`成功撤销 ${successCount} 个订单`)
      // 刷新委托单记录
      await loadData(true)
      // 清空选择
      selectedOrders.value = []
    }
    
    if (failureCount > 0) {
      showToast(`有 ${failureCount} 个订单撤销失败`)
    }
  } catch (error) {
    console.error('批量撤单失败:', error)
    showToast('网络错误，请稍后重试')
  } finally {
    cancelLoading.value = false
    batchCancelDialogVisible.value = false
  }
}

function toCsvValue(v: unknown): string {
  const s = String(v ?? '')
  if (s.includes('"') || s.includes(',') || s.includes('\n')) {
    return `"${s.replaceAll('"', '""')}"`
  }
  return s
}

function downloadCsv(filename: string, headers: string[], rows: Array<Array<unknown>>) {
  const lines: string[] = []
  lines.push(headers.map(toCsvValue).join(','))
  for (const r of rows) {
    lines.push(r.map(toCsvValue).join(','))
  }
  const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' })
  const link = document.createElement('a')
  const url = URL.createObjectURL(blob)
  link.setAttribute('href', url)
  link.setAttribute('download', filename)
  link.style.visibility = 'hidden'
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

async function exportToCSV() {
  const date = new Date().toISOString().split('T')[0]
  if (activeTab.value === 'trades') {
    if (trades.value.length === 0) {
      showToast('暂无记录，无法导出')
      return
    }
    loadingState.value.export = true
    try {
      downloadCsv(
        `trades_${date}.csv`,
        ['trade_id', 'symbol', 'direction', 'offset', 'price', 'volume', 'trade_time', 'fee', 'order_id'],
        trades.value.map(t => [t.trade_id, t.symbol, t.direction, t.offset, t.price, t.volume, t.trade_time, t.fee, t.order_id])
      )
      showToast('导出成功')
    } finally {
      loadingState.value.export = false
    }
    return
  }

  if (orders.value.length === 0) {
    showToast('暂无记录，无法导出')
    return
  }
  loadingState.value.export = true
  try {
    downloadCsv(
      `orders_${date}.csv`,
      ['order_id', 'symbol', 'direction', 'offset', 'limit_price', 'volume_orign', 'volume_left', 'status', 'insert_time', 'exchange_order_id'],
      orders.value.map(o => [o.order_id, o.symbol, o.direction, o.offset, o.limit_price, o.volume_orign, o.volume_left, o.status, o.insert_time, o.exchange_order_id])
    )
    showToast('导出成功')
  } finally {
    loadingState.value.export = false
  }
}
</script>

<template>
  <div class="page">
    <!-- 全局加载状态 -->
    <LoadingComponent v-if="loadingState.page" text="加载交易记录..." />
    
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

    <!-- 标签页切换 -->
    <div class="mode-tags">
      <span 
        class="mode-tag" 
        :class="{ active: activeTab === 'trades' }"
        @click="activeTab = 'trades'"
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icon">
          <polyline points="20 6 9 17 4 12"></polyline>
        </svg> 成交记录
      </span>
      <span 
        class="mode-tag" 
        :class="{ active: activeTab === 'orders' }"
        @click="activeTab = 'orders'"
      >
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="icon">
          <circle cx="12" cy="12" r="10"></circle>
          <polyline points="12 6 12 12 16 14"></polyline>
        </svg> 委托单记录
      </span>
    </div>

    <!-- 时间范围筛选（仅成交记录） -->
    <div v-if="activeTab === 'trades'">
      <div class="filter-options">
        <button 
          class="filter-btn" 
          :class="{ active: timeRange === 'all' }"
          @click="timeRange = 'all'"
        >
          全部
        </button>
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

    <!-- 状态筛选（仅委托单） -->
    <div v-if="activeTab === 'orders'">
      <div class="filter-options">
        <button 
          class="filter-btn" 
          :class="{ active: status === 'ALIVE' }"
          @click="status = 'ALIVE'"
        >
          未成交
        </button>
        <button 
          class="filter-btn" 
          :class="{ active: status === 'PARTIAL' }"
          @click="status = 'PARTIAL'"
        >
          部分成交
        </button>
        <button 
          class="filter-btn" 
          :class="{ active: status === 'FINISHED' }"
          @click="status = 'FINISHED'"
        >
          已撤单
        </button>
      </div>
    </div>

    <!-- 交易统计信息 -->
    <TradingStatsCard
      v-if="activeTab === 'trades'"
      :total-trades="statisticsData.totalTrades"
      :win-rate="statisticsData.winRate"
      :total-profit="statisticsData.totalProfit"
    />

    <!-- 成交记录列表 -->
    <div class="records-card" v-if="activeTab === 'trades'">
      <div class="records-header">
        <span class="records-title">成交记录</span>
        <span v-if="trades.length > 0" class="records-count">{{ totalRecords }} 条</span>
      </div>
      <div class="records-content">
        <div v-if="loading" class="loading-state">
          <div class="loading-spinner"></div>
          <div class="loading-text">正在加载成交记录...</div>
        </div>
        <div v-else-if="trades.length === 0" class="empty-state">
          <div class="empty-icon">📋</div>
          <div v-if="tradesError" class="empty-text">{{ tradesError }}</div>
          <template v-else>
            <div class="empty-text" v-if="timeRange === 'today'">今日暂无成交记录</div>
            <div class="empty-text" v-else-if="timeRange === 'week'">本周暂无成交记录</div>
            <div class="empty-text" v-else-if="timeRange === 'month'">本月暂无成交记录</div>
            <div class="empty-text" v-else>暂无成交记录</div>
            <div class="empty-subtext" v-if="timeRange === 'today' && hasAnyTrades">您可以查看其他时间范围的成交记录</div>
            <div class="empty-subtext" v-else>开始您的第一笔交易吧</div>
            <div class="empty-actions" v-if="timeRange === 'today' && hasAnyTrades">
              <button class="action-btn" @click="timeRange = 'week'">查看本周交易</button>
              <button class="action-btn" @click="timeRange = 'month'">查看本月交易</button>
            </div>
          </template>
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
            v-for="trade in trades" 
            :key="trade.trade_id"
            class="record-item"
          >
            <div class="record-content">
              <div class="record-header">
                <div class="record-info">
                  <span class="record-symbol">{{ formatSymbol(trade.symbol) }}</span>
                  <span class="record-time">{{ formatDate(trade.trade_time) }}</span>
                </div>
                <span class="record-direction" :class="trade.direction.toLowerCase()">
                  {{ trade.direction === 'BUY' ? '买入' : '卖出' }}
                </span>
              </div>
              <div class="record-body">
                <div class="record-detail">
                  <span class="detail-label">操作</span>
                  <span class="detail-value">{{ trade.offset === 'OPEN' ? '开仓' : trade.offset === 'CLOSE' ? '平仓' : trade.offset === 'CLOSE_TODAY' ? '平今' : '平昨' }}</span>
                </div>
                <div class="record-detail">
                  <span class="detail-label">数量</span>
                  <span class="detail-value">{{ trade.volume }}</span>
                </div>
              </div>
              <div class="record-footer">
                <div class="record-footer-left">
                  <div class="record-detail">
                    <span class="detail-label">价格</span>
                    <span class="detail-value">{{ trade.price.toLocaleString() }}</span>
                  </div>
                  <div class="record-detail">
                    <span class="detail-label">手续费</span>
                    <span class="detail-value">{{ trade.fee.toLocaleString() }}</span>
                  </div>
                </div>
                <span class="record-status completed">
                  已成交
                </span>
              </div>
            </div>
          </div>
          
          <!-- 上拉加载更多指示器 -->
          <div v-if="isLoadingMore" class="loading-more">
            <div class="loading-spinner-sm"></div>
            <div class="loading-more-text">加载中...</div>
          </div>
          
          <!-- 没有更多数据 -->
          <div v-else-if="!canLoadMore && trades.length > 0 && isListOverflow" class="no-more">
            <div class="no-more-text">已加载全部数据</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 委托单记录列表 -->
    <div class="records-card" v-else>
      <div class="records-header">
        <span class="records-title">委托单记录</span>
        <div class="batch-actions" v-if="orders.length > 0 && status !== 'FINISHED'">
          <button 
            class="batch-btn select-all-btn" 
            @click="toggleSelectAll"
          >
            {{ selectedOrders.length === orders.length ? '取消全选' : '全选' }}
          </button>
          <button 
            class="batch-btn cancel-all-btn" 
            @click="openBatchCancelDialog"
            :disabled="selectedOrders.length === 0"
          >
            批量撤单 ({{ selectedOrders.length }})
          </button>
        </div>
        <span v-else class="records-count">{{ totalRecords }} 条</span>
      </div>
      <div class="orders-content">
        <div v-if="loading" class="loading-state">
          <div class="loading-spinner"></div>
          <div class="loading-text">正在加载委托单记录...</div>
        </div>
        <div v-else-if="orders.length === 0" class="empty-state">
          <div class="empty-icon">📝</div>
          <div v-if="ordersError" class="empty-text">{{ ordersError }}</div>
          <div v-else class="empty-text">暂无委托单记录</div>
          <div v-if="!ordersError" class="empty-subtext">开始您的第一笔委托吧</div>
        </div>
        <div v-else
          ref="recordsListRef"
          class="records-list orders-list"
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
            v-for="order in orders" 
            :key="order.order_id"
            class="record-item"
          >
            <div class="record-checkbox" v-if="!isOrderCancelled(order.status, order.volume_left)">
              <input 
                type="checkbox" 
                :checked="selectedOrders.some(o => o.order_id === order.order_id)"
                :disabled="isOrderCancelled(order.status, order.volume_left)"
                @change="toggleOrderSelection(order)"
                class="checkbox"
              />
            </div>
            <div class="record-content">
              <div class="record-header">
                <div class="record-info">
                  <span class="record-symbol">{{ formatSymbol(order.symbol) }}</span>
                  <span class="record-time">{{ formatDate(order.insert_time) }}</span>
                </div>
                <span class="record-direction" :class="order.direction.toLowerCase()">
                  {{ order.direction === 'BUY' ? '买入' : '卖出' }}
                </span>
              </div>
            <div class="record-body">
              <div class="record-detail">
                <span class="detail-label">操作</span>
                <span class="detail-value">{{ order.offset === 'OPEN' ? '开仓' : order.offset === 'CLOSE' ? '平仓' : order.offset === 'CLOSE_TODAY' ? '平今' : '平昨' }}</span>
              </div>
              <div class="record-detail">
                <span class="detail-label">价格</span>
                <span class="detail-value">{{ order.limit_price.toLocaleString() }}</span>
              </div>
              <div class="record-detail">
                <span class="detail-label">数量</span>
                <span class="detail-value">{{ order.volume_orign }}</span>
              </div>
            </div>
            <div class="record-footer">
              <div class="record-footer-left">
                <div class="record-detail">
                  <span class="detail-label">已成交</span>
                  <span class="detail-value">{{ order.volume_orign - order.volume_left }}</span>
                </div>
              </div>
              <div class="record-footer-right">
                <span class="detail-value status" :class="getOrderStatusClass(order)">
                  {{ getOrderStatusText(order) }}
                </span>
                <button 
                  v-if="canCancelOrder(order.status)" 
                  class="cancel-btn" 
                  :disabled="cancelLoading"
                  @click="openCancelDialog(order)"
                >
                  撤单
                </button>
              </div>
            </div>
            </div>
          </div>
          
          <!-- 上拉加载更多指示器 -->
          <div v-if="isLoadingMore" class="loading-more">
            <div class="loading-spinner-sm"></div>
            <div class="loading-more-text">加载中...</div>
          </div>
          
          <!-- 没有更多数据 -->
          <div v-else-if="!canLoadMore && orders.length > 0 && isListOverflow" class="no-more">
            <div class="no-more-text">已加载全部数据</div>
          </div>
        </div>
      </div>
    </div>

    <!-- 撤单确认对话框 -->
    <Popup v-model:show="cancelDialogVisible" position="center" :round="true" class="cancel-dialog" :z-index="3000" teleport="body" :overlay-style="{ backgroundColor: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(8px)', WebkitBackdropFilter: 'blur(8px)' }">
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

    <!-- 批量撤单确认对话框 -->
    <Popup v-model:show="batchCancelDialogVisible" position="center" :round="true" class="cancel-dialog" :z-index="3000" teleport="body" :overlay-style="{ backgroundColor: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(8px)', WebkitBackdropFilter: 'blur(8px)' }">
      <div class="dialog-content">
        <div class="dialog-title">批量撤单</div>
        <div class="dialog-message">
          确定要撤销选中的 <span class="order-id">{{ selectedOrders.length }}</span> 个订单吗？
        </div>
        <div class="dialog-actions">
          <button class="btn-cancel" @click="batchCancelDialogVisible = false">取消</button>
          <button class="btn-confirm" @click="confirmBatchCancel" :disabled="cancelLoading">
            <span v-if="!cancelLoading">确认批量撤单</span>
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

/* 模式标签容器 */
.mode-tags {
  display: flex;
  gap: 12px;
  background: #f8fafc;
  padding: 6px;
  margin-bottom: 6px;
  border-radius: 12px;
}

/* 模式标签 */
.mode-tag {
  flex: 1;
  text-align: center;
  padding: 8px 16px;
  font-weight: 600;
  font-size: 14px;
  border-radius: 8px;
  background: transparent;
  border: 1px solid #e2e8f0;
  color: #475569;
  transition: all 0.2s ease;
  cursor: pointer;
  font-family: inherit;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  margin-bottom: 6px;
}

.mode-tag svg {
  font-size: 13px;
  width: 16px;
  height: 16px;
}

.mode-tag:active {
  transform: scale(0.96);
}

.mode-tag.active {
  background: #eef2ff;
  color: #2563eb;
  box-shadow: 0 2px 8px rgba(37, 99, 235, 0.2);
  border-color: #cbd5ff;
}

/* 页面内容 */
.page {
  max-height: 100%;
  min-height: auto;
  padding: 16px 16px calc(var(--bottom-nav-height) + var(--safe-area-inset-bottom, 0px));
  background: #f8fafc;
  font-family: var(--font-family);
  box-sizing: border-box;
  transition: all 0.3s ease;
  overflow: hidden;
}

/* 卡片基础样式 */
.filter-card {
  background: #ffffff;
  border-radius: 16px;
  padding: 16px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06);
  transition: all 0.3s ease;
  margin-bottom: 16px;
  border: 1px solid #e2e8f0;
}

.records-card {
  background: #ffffff;
  border-radius: 16px;
  border: 1px solid #e2e8f0;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.06);
  transition: all 0.3s ease;
  overflow: hidden;
  margin-bottom: 0;
  padding: 0;
}

.records-card:hover {
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.1);
  transform: translateY(-2px);
}

.records-card:active {
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
  transform: translateY(0);
}

/* 卡片头部 */
.filter-header,
.records-header {
  padding: var(--space-md);
  border-bottom: 1px solid var(--color-border-light);
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}



/* 批量操作按钮 */
.batch-actions {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  align-items: center;
}

.batch-btn {
  padding: 3px 12px;
  border: 1px solid #e2e8f0;
  border-radius: 14px;
  background: #ffffff;
  font-size: 12px;
  color: #64748b;
  cursor: pointer;
  transition: all 0.3s ease;
  font-weight: 500;
  min-height: 28px;
  box-sizing: border-box;
}

.batch-btn:hover {
  background: #f1f5f9;
  border-color: #cbd5e1;
  color: #334155;
  transform: translateY(-1px);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
}

.batch-btn:active {
  transform: scale(0.96);
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.1);
}

.batch-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  background: #f1f5f9;
  border-color: #e2e8f0;
}

.select-all-btn {
  border-color: #93c5fd;
  color: #3b82f6;
  background: rgba(59, 130, 246, 0.05);
}

.select-all-btn:hover {
  background: rgba(59, 130, 246, 0.1);
  border-color: #60a5fa;
  color: #2563eb;
}

.cancel-all-btn {
  border-color: #fca5a5;
  color: #ef4444;
  background: rgba(239, 68, 68, 0.05);
}

.cancel-all-btn:hover {
  background: rgba(239, 68, 68, 0.1);
  border-color: #f87171;
  color: #dc2626;
  box-shadow: 0 2px 8px rgba(239, 68, 68, 0.2);
}

/* 记录项选择框 */
.record-item {
  display: flex;
  align-items: flex-start;
  padding: 14px 16px;
  border-bottom: 1px solid var(--color-border-light);
  transition: all var(--transition-normal);
}

.record-checkbox {
  margin-right: 14px;
  padding-top: 4px;
}

.checkbox {
  width: 18px;
  height: 18px;
  cursor: pointer;
  accent-color: #3b82f6;
  transition: all 0.3s ease;
}

.checkbox:hover {
  transform: scale(1.05);
}

.checkbox:active {
  transform: scale(0.95);
}

.record-content {
  flex: 1;
}

.record-item:hover {
  background: var(--color-bg-lighter);
}

.record-item:active {
  background: var(--color-border);
  transform: translateY(-1px);
}

.filter-title,
.records-title {
  font-size: 16px;
  font-weight: 600;
  color: #1e293b;
}

.records-count {
  font-size: 13px;
  color: #94a3b8;
  background: #f1f5f9;
  padding: 3px 12px;
  border-radius: 16px;
  transition: all 0.3s ease;
}

.records-count:hover {
  background: #e2e8f0;
  color: #64748b;
  transform: translateY(-1px);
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
  gap: 8px;
  flex-wrap: wrap;
  background: #f8fafc;
  padding: 6px;
  border-radius: 12px;
  margin-bottom: 6px;
}

.filter-btn {
  flex: 1;
  text-align: center;
  padding: 8px 16px;
  font-weight: 600;
  font-size: 14px;
  border-radius: 8px;
  background: transparent;
  border: 1px solid #e2e8f0;
  color: #475569;
  transition: all 0.2s ease;
  cursor: pointer;
  font-family: inherit;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  margin-bottom: 0;
}

.filter-btn:hover {
  background: #f1f5f9;
  border-color: #cbd5e1;
  color: #334155;
  transform: translateY(-1px);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
}

.filter-btn:active {
  transform: scale(0.96);
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.1);
}

.filter-btn.active {
  background: #eef2ff;
  color: #2563eb;
  box-shadow: 0 2px 8px rgba(37, 99, 235, 0.2);
  border-color: #cbd5ff;
  transform: translateY(-1px);
}

/* 响应式筛选条件样式 */
@media screen and (max-width: 375px) {
  .filter-options {
    padding: 6px;
    gap: 6px;
  }
  
  .filter-btn {
    padding: 6px 12px;
    font-size: 12px;
  }
}

@media screen and (max-width: 320px) {
  .filter-options {
    padding: 4px;
    gap: 4px;
  }
  
  .filter-btn {
    padding: 4px 8px;
    font-size: 11px;
  }
}

/* 交易记录内容 */
.records-content {
  min-height: 200px;
}

/* 外层容器 - 固定高度 */
.outer-container {
  height: calc(100vh - 480px - var(--safe-area-inset-bottom, 0px));
  position: relative;
  overflow: hidden;
}

/* 内层容器 - 由内容自然撑开高度 */
.records-list {
  height: 100%;
  overflow-y: auto;
  overflow-x: hidden;
  -webkit-overflow-scrolling: touch;
  scroll-behavior: smooth;
  overscroll-behavior-y: contain;
  scrollbar-width: thin;
  scrollbar-color: rgba(193, 193, 193, 0.5) rgba(241, 241, 241, 0.5);
}

.orders-content {
  min-height: auto!important;
}

/* 委托单列表特定样式 */
.orders-list {
  max-height: calc(100vh - 310px - var(--safe-area-inset-bottom, 0px))!important;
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
    max-height: calc(100vh - 460px - var(--safe-area-inset-bottom, 0px));
  }
  .outer-container {
    height: calc(100vh - 480px - var(--safe-area-inset-bottom, 0px));
  }
  .orders-list {
    max-height: calc(100vh - 310px - var(--safe-area-inset-bottom, 0px))!important;
  }
}

/* 小屏幕iPhone适配 */
@media only screen and (max-width: 375px) {
  .records-list {
    max-height: calc(100vh - 450px - var(--safe-area-inset-bottom, 0px));
  }
  .outer-container {
    height: calc(100vh - 480px - var(--safe-area-inset-bottom, 0px));
  }
  .orders-list {
    max-height: calc(100vh - 310px - var(--safe-area-inset-bottom, 0px))!important;
  }
}

/* 大屏幕iPhone适配 */
@media only screen and (min-width: 394px) and (max-width: 428px) {
  .records-list {
    max-height: calc(100vh - 470px - var(--safe-area-inset-bottom, 0px));
  }
  .outer-container {
    height: calc(100vh - 480px - var(--safe-area-inset-bottom, 0px));
  }
  .orders-list {
    max-height: calc(100vh - 310px - var(--safe-area-inset-bottom, 0px))!important;
  }
}

/* 横屏适配 */
@media only screen and (orientation: landscape) {
  .records-list {
    max-height: calc(100vh - 380px - var(--safe-area-inset-bottom, 0px));
  }
  .outer-container {
    height: calc(100vh - 480px - var(--safe-area-inset-bottom, 0px));
  }
  .orders-list {
    max-height: calc(100vh - 310px - var(--safe-area-inset-bottom, 0px))!important;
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
  padding: 14px 16px;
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
  margin-bottom: 10px;
}

.record-info {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 10px;
}

.record-symbol {
  font-size: 14px;
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.record-time {
  font-size: 12px;
  color: var(--color-text-muted);
}

.record-direction {
  font-size: 12px;
  font-weight: var(--font-weight-semibold);
  padding: 3px 10px;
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
  gap: 12px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}

.record-detail {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 6px;
  flex: 1;
  min-width: 90px;
}

.record-detail:first-child {
  justify-content: flex-start;
}

.record-detail:nth-child(2) {
  justify-content: center;
}

.record-detail:last-child {
  justify-content: flex-end;
}

.detail-label {
  font-size: 12px;
  color: var(--color-text-muted);
  font-weight: var(--font-weight-medium);
}

.detail-value {
  font-size: 14px;
  font-weight: var(--font-weight-semibold);
  color: var(--color-text-primary);
}

.detail-value.status {
  padding: 2px 6px;
  border-radius: var(--radius-full);
  font-size: 10px;
}

.detail-value.status {
  padding: 3px 10px;
  border-radius: var(--radius-full);
  font-size: 12px;
  font-weight: var(--font-weight-semibold);
  transition: all 0.3s ease;
}

.detail-value.alive {
  background: rgba(245, 158, 11, 0.1);
  color: #f59e0b;
}

.detail-value.partial {
  background: rgba(239, 68, 68, 0.1);
  color: #ef4444;
}

.detail-value.finished {
  background: rgba(16, 185, 129, 0.1);
  color: #10b981;
}

.detail-value.cancelled {
  background: rgba(107, 114, 128, 0.1);
  color: #6b7280;
  padding: 0 !important;
}

.record-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.record-footer-left {
  display: flex;
  align-items: center;
  flex: 1;
  gap: 24px;
}

.record-footer-left .record-detail {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 100px;
}

.record-footer-left .record-detail .detail-label {
  /* min-width: 40px; */
  text-align: left;
}

.record-footer-left .record-detail .detail-value {
  text-align: left;
  flex: 1;
}

.record-footer-right {
  display: flex;
  align-items: center;
  gap: 10px;
}

/* 记录状态标签 */
.record-status {
  font-size: 10px;
  color: var(--color-text-muted);
  background: var(--color-bg-lighter);
  padding: 1px 6px;
  border-radius: var(--radius-full);
  font-weight: var(--font-weight-medium);
}

.record-status.completed {
  background: rgba(16, 185, 129, 0.1);
  color: var(--color-success);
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
  padding: 3px;
  background: transparent;
  border-top: 1px solid var(--color-border-light);
  border-radius: 0 0 3px 3px;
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
  .record-item {
    -webkit-tap-highlight-color: transparent;
  }
  
  .records-list {
    -webkit-overflow-scrolling: touch;
  }
  
  .header-title,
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
    font-size: 20px;
  }
  
  .header-icon {
    width: 40px;
    height: 40px;
  }
  
  .page {
    padding: 12px 12px calc(60px + var(--safe-area-inset-bottom, 0px));
  }
  
  .filter-header,
  .records-header {
    padding: var(--space-md);
  }
  
  .filter-content {
    padding: 16px;
  }
  
  .filter-btn {
    padding: 6px 12px;
    font-size: 12px;
  }
  
  .record-item {
    padding: 12px 16px;
  }
  
  .record-header {
    margin-bottom: 8px;
  }
  
  .record-info {
    gap: 8px;
  }
  
  .record-symbol {
    font-size: 14px;
  }
  
  .record-time {
    font-size: 11px;
  }
  
  .record-direction {
    font-size: 11px;
    padding: 3px 8px;
  }
  
  .record-body {
    gap: 8px;
    margin-bottom: 8px;
  }
  
  .record-detail {
    flex-direction: row;
    justify-content: space-between;
    gap: 6px;
    min-width: 80px;
  }
  
  .detail-label {
    font-size: 12px;
  }
  
  .detail-value {
    font-size: 12px;
  }
  
  .empty-icon {
    font-size: 56px;
  }
  
  .empty-text {
    font-size: 14px;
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
  font-size: 12px;
  color: #3b82f6;
  background: rgba(59, 130, 246, 0.1);
  padding: 3px 10px;
  border-radius: var(--radius-full);
  cursor: pointer;
  transition: all 0.3s ease;
  border: 1px solid rgba(59, 130, 246, 0.2);
  outline: none;
  font-weight: var(--font-weight-semibold);
}

.cancel-btn:hover {
  background: rgba(59, 130, 246, 0.2);
  color: #2563eb;
  transform: translateY(-1px);
  box-shadow: 0 2px 8px rgba(59, 130, 246, 0.2);
  border-color: rgba(59, 130, 246, 0.4);
}

.cancel-btn:active {
  transform: scale(0.96);
  box-shadow: 0 1px 4px rgba(59, 130, 246, 0.2);
}

.cancel-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  background: rgba(59, 130, 246, 0.05);
  border-color: rgba(59, 130, 246, 0.1);
}

/* 撤单对话框 */
.cancel-dialog {
  width: 85%;
  max-width: 320px;
  background: #ffffff;
  border-radius: 16px;
  padding: 24px;
  box-shadow: 0 12px 40px rgba(0, 0, 0, 0.18);
  border: 1px solid #e2e8f0;
}

.dialog-content {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 20px;
}

.dialog-title {
  font-size: 18px;
  font-weight: 600;
  color: #1e293b;
  margin-bottom: 8px;
  text-align: center;
}

.dialog-message {
  font-size: 14px;
  color: #64748b;
  text-align: center;
  margin-bottom: 8px;
  line-height: 1.5;
  max-width: 280px;
}

.order-id {
  font-weight: 600;
  color: #3b82f6;
}

.dialog-actions {
  display: flex;
  gap: 16px;
  width: 100%;
  justify-content: center;
  margin-top: 8px;
}

.btn-cancel,
.btn-confirm {
  padding: 10px 28px;
  border-radius: 24px;
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.3s ease;
  border: 1px solid transparent;
  outline: none;
  min-width: 100px;
  text-align: center;
}

.btn-cancel {
  background: #f1f5f9;
  color: #64748b;
  border: 1px solid #e2e8f0;
}

.btn-cancel:hover {
  background: #e2e8f0;
  color: #334155;
  transform: translateY(-1px);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
}

.btn-confirm {
  background: #3b82f6;
  color: #ffffff;
  border: 1px solid #3b82f6;
}

.btn-confirm:hover {
  background: #2563eb;
  box-shadow: 0 4px 12px rgba(59, 130, 246, 0.3);
  transform: translateY(-1px);
}

.btn-confirm:disabled {
  background: #93c5fd;
  cursor: not-allowed;
  opacity: 0.7;
  border-color: #93c5fd;
}

.btn-cancel:active,
.btn-confirm:active {
  transform: scale(0.96);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
}
</style>
