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
  const isTradingTime = ref(true)
  const lastUpdateTs = ref(0)
  const positions = ref<any[]>([])
  const wsStatus = ref<WebSocketStatus>('disconnected')
  
  // WebSocket 实例
  let wsInstance: ReturnType<typeof useWebSocket> | null = null
  
  const wsUrl = computed(() => buildWsUrl(userStore.token || ''))

  function connect() {
    // 幂等检查：如果已经连接或正在连接，则不再重复操作
    if (wsInstance && (wsStatus.value === 'connected' || wsStatus.value === 'connecting')) {
      console.log('AccountStore: WebSocket is already connected or connecting, skipping...')
      return
    }

    if (wsInstance) {
      console.log('AccountStore: Disconnecting old instance...')
      wsInstance.disconnect()
      wsInstance = null
    }
    
    if (!userStore.token) return
    
    console.log('AccountStore: Establishing new WebSocket connection...')
    wsInstance = useWebSocket(
      wsUrl.value,
      (msg: any) => {
        if (msg?.type === 'account' && msg.data) {
          const d = msg.data
          lastUpdateTs.value = Date.now()
          if (typeof d.total_asset === 'number') totalAsset.value = d.total_asset
          if (typeof d.today_pnl === 'number') todayPnl.value = d.today_pnl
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
    // 保护逻辑：
    // 1. 如果 WS 已经在线且数据更新时间在 10 秒内，绝对不使用 API 数据覆盖（防止缓存导致的跳变）
    // 2. 如果 WS 不在线或数据太老，才接受 API 数据
    const isWsHealthy = wsStatus.value === 'connected' && (now - lastUpdateTs.value < 10000)
    
    if (!isWsHealthy) {
      if (typeof summary.total_asset === 'number') {
        totalAsset.value = summary.total_asset
        console.log('AccountStore: Updated asset from API fallback')
      }
      if (typeof summary.today_pnl === 'number') todayPnl.value = summary.today_pnl
      if (typeof summary.realized_pnl === 'number') realizedPnl.value = summary.realized_pnl
      if (typeof summary.floating_pnl === 'number') floatingPnl.value = summary.floating_pnl
      if (typeof summary.is_trading_time === 'boolean') isTradingTime.value = summary.is_trading_time
    } else {
      console.log('AccountStore: Skipped API update to protect live WS data')
    }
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
