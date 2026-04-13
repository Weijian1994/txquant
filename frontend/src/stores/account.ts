import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { useWebSocket, buildWsUrl, type WebSocketStatus } from '../composables/useWebSocket'
import { useUserStore } from './user'

export const useAccountStore = defineStore('account', () => {
  const userStore = useUserStore()
  
  // 账户状态
  const totalAsset = ref(0)
  const todayPnl = ref(0)
  const realizedPnl = ref(0)
  const floatingPnl = ref(0)
  const isTradingTime = ref(false)
  const lastUpdateTs = ref(0)
  const positions = ref<any[]>([])
  const wsStatus = ref<WebSocketStatus>('disconnected')
  
  // WebSocket 实例
  let wsInstance: ReturnType<typeof useWebSocket> | null = null
  
  const wsUrl = computed(() => buildWsUrl(userStore.token || ''))

  function connect() {
    // 检查是否已经有连接，如果有就不重新连接
    if (wsInstance && wsStatus.value === 'connected') {
      console.log('AccountStore: WebSocket already connected, skipping reconnection')
      return
    }
    
    // 如果有旧连接但断开了，先清理
    if (wsInstance) {
      console.log('AccountStore: Cleaning up old disconnected instance...')
      wsInstance.disconnect()
      wsInstance = null
    }
    
    if (!userStore.token) return
    
    console.log('AccountStore: Establishing new WebSocket connection...')
    wsInstance = useWebSocket(
      wsUrl.value,
      (msg: any) => {
        console.log('AccountStore: Received message:', msg)
        if (msg?.type === 'account' && msg.data) {
          const d = msg.data
          console.log('AccountStore: Received account data:', d)
          lastUpdateTs.value = Date.now()
          if (typeof d.total_asset === 'number') totalAsset.value = d.total_asset
          if (typeof d.today_pnl === 'number') {
            todayPnl.value = d.today_pnl
            console.log('AccountStore: Updated todayPnl to:', d.today_pnl)
          }
          if (typeof d.realized_pnl === 'number') realizedPnl.value = d.realized_pnl
          if (typeof d.floating_pnl === 'number') floatingPnl.value = d.floating_pnl
          if (typeof d.is_trading_time === 'boolean') isTradingTime.value = d.is_trading_time
        }
        if (msg?.type === 'position' && Array.isArray(msg.data)) {
          // 无论data是否为空数组，都更新positions.value
          positions.value = msg.data
        }
      },
      (status: WebSocketStatus) => {
        wsStatus.value = status
      }
    )
    wsInstance.connect()
  }

  function disconnect() {
    if (wsInstance) {
      wsInstance.disconnect()
      wsInstance = null
    }
    wsStatus.value = 'disconnected'
  }

  function updateFromApi(summary: any) {
    const now = Date.now()
    
    // 总是使用API数据更新，确保页面刷新时能获取到最新数据
    // 不再依赖WebSocket连接状态，因为页面刷新时WebSocket会重新连接
    if (typeof summary.total_asset === 'number') {
      totalAsset.value = summary.total_asset
      console.log('AccountStore: Updated asset from API')
    }
    if (typeof summary.today_pnl === 'number') {
      todayPnl.value = summary.today_pnl
      console.log('AccountStore: Updated todayPnl to:', summary.today_pnl)
    }
    if (typeof summary.realized_pnl === 'number') {
      realizedPnl.value = summary.realized_pnl
    }
    if (typeof summary.floating_pnl === 'number') {
      floatingPnl.value = summary.floating_pnl
    }
    
    // 总是更新交易时间状态，确保及时反映市场状态
    if (typeof summary.is_trading_time === 'boolean') {
      isTradingTime.value = summary.is_trading_time
      console.log('AccountStore: Updated isTradingTime to:', summary.is_trading_time)
    }
    
    // 更新最后更新时间
    lastUpdateTs.value = now
  }

  return {
    totalAsset,
    todayPnl,
    realizedPnl,
    floatingPnl,
    isTradingTime,
    positions,
    wsStatus,
    connect,
    disconnect,
    updateFromApi,
    lastUpdateTs
  }
})
