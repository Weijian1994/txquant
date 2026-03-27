import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { useWebSocket, buildWsUrl, type WebSocketStatus } from '../composables/useWebSocket'
import { useUserStore } from './user'

export const useAccountStore = defineStore('account', () => {
  const userStore = useUserStore()
  
  // 账户状态
  const totalAsset = ref(0)
  const todayPnl = ref(0)
  const lastUpdateTs = ref(0)
  const positions = ref<any[]>([])
  const wsStatus = ref<WebSocketStatus>('disconnected')
  
  // WebSocket 实例
  let wsInstance: ReturnType<typeof useWebSocket> | null = null
  
  const wsUrl = computed(() => buildWsUrl(userStore.token || ''))

  function connect() {
    if (wsInstance) {
      wsInstance.disconnect()
      wsInstance = null
    }
    
    if (!userStore.token) return
    
    console.log('AccountStore: Connecting WebSocket...')
    wsInstance = useWebSocket(
      wsUrl.value,
      (msg: any) => {
        if (msg?.type === 'account' && msg.data) {
          const d = msg.data
          lastUpdateTs.value = Date.now()
          if (typeof d.total_asset === 'number') totalAsset.value = d.total_asset
          if (typeof d.today_pnl === 'number') todayPnl.value = d.today_pnl
        }
        if (msg?.type === 'position' && Array.isArray(msg.data)) {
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
    // 如果 WS 不在线或者 WS 数据太老，才使用 API 数据
    if (wsStatus.value !== 'connected' || (now - lastUpdateTs.value > 5000)) {
      if (typeof summary.total_asset === 'number') totalAsset.value = summary.total_asset
      if (typeof summary.today_pnl === 'number') todayPnl.value = summary.today_pnl
    }
  }

  return {
    totalAsset,
    todayPnl,
    positions,
    wsStatus,
    connect,
    disconnect,
    updateFromApi,
    lastUpdateTs
  }
})
