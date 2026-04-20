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
  // API数据加载标志，用于处理WebSocket初始化数据闪烁问题
  const hasApiData = ref(false)
  // API最后更新时间戳 - 用于避免API和WebSocket数据冲突
  const lastApiUpdateTs = ref(0)
  // API更新后的静默期（毫秒） - 这段时间内忽略WebSocket数据更新
  // 专业期货软件交易数据更新频率为3-5秒，设置为2000ms保持数据一致性的同时减少延迟
  const API_SILENCE_PERIOD = 2000
  // 数据缓存，用于短时间内数据一致性检查
  const dataCache = ref({
    totalAsset: 0,
    todayPnl: 0,
    lastUpdate: 0
  })
  // 数据更新阈值（毫秒） - 专业期货软件交易数据更新频率为3-5秒，设置为1500ms平衡实时性和稳定性
  const DATA_UPDATE_THRESHOLD = 1500
  // 数据变化阈值（百分比） - 减少到 0.01%，提高数据敏感度
  const DATA_CHANGE_THRESHOLD = 0.01 // 1%
  
  // WebSocket 实例
  let wsInstance: ReturnType<typeof useWebSocket> | null = null
  // 消息队列，用于批量处理
  let messageQueue: any[] = []
  // 防抖定时器
  let debounceTimer: ReturnType<typeof setTimeout> | null = null
  // 消息处理间隔（毫秒）
  const MESSAGE_PROCESS_INTERVAL = 500
  
  const wsUrl = computed(() => buildWsUrl(userStore.token || ''))

  // 检查数据是否稳定
  function isDataStable(newValue: number, oldValue: number): boolean {
    // 避免除以0
    if (oldValue === 0) return newValue === 0
    // 计算变化百分比
    const changePercent = Math.abs((newValue - oldValue) / oldValue)
    return changePercent <= DATA_CHANGE_THRESHOLD
  }

  // 批量处理消息
  function processMessageQueue() {
    if (messageQueue.length === 0) return
    
    // 合并消息
    const mergedMessage = {
      account: messageQueue.find(msg => msg?.type === 'account'),
      position: messageQueue.find(msg => msg?.type === 'position'),
      status: messageQueue.find(msg => msg?.type === 'status')
    }
    
    // 使用requestAnimationFrame优化UI更新
    requestAnimationFrame(() => {
      const now = Date.now()
      
      // 检查是否在API静默期内
      const isInApiSilencePeriod = now - lastApiUpdateTs.value < API_SILENCE_PERIOD
      
      // 处理账户消息
      if (mergedMessage.account?.data) {
        const d = mergedMessage.account.data
        lastUpdateTs.value = now
        
        // 如果API数据已加载，忽略WebSocket的初始化数据（默认值10,000,000）
        if (hasApiData.value) {
          // 检查是否为初始化数据（默认值）
          const isInitialData = d.total_asset === 10000000
          if (isInitialData) {
            console.log('AccountStore: Ignoring initial WebSocket data after API data loaded')
          } else if (isInApiSilencePeriod) {
            console.log('AccountStore: Ignoring WebSocket update during API silence period')
            // 静默期内只更新交易时间状态
            if (typeof d.is_trading_time === 'boolean') isTradingTime.value = d.is_trading_time
          } else {
            // 检查数据是否有效
            const isInvalidData = d.total_asset <= 0 || isNaN(d.total_asset)
            if (isInvalidData) {
              console.log('AccountStore: Ignoring invalid WebSocket data')
              return
            }
            
            // 非交易时间忽略资产数据更新，只更新交易时间状态
            if (!d.is_trading_time) {
              console.log('AccountStore: Ignoring WebSocket data update during non-trading time')
              // 只更新交易时间状态
              if (typeof d.is_trading_time === 'boolean') isTradingTime.value = d.is_trading_time
              return
            }
            
            // 检查数据是否稳定且在时间阈值内
            const isWithinTimeThreshold = now - dataCache.value.lastUpdate < DATA_UPDATE_THRESHOLD
            
            // 更新总资产
            if (typeof d.total_asset === 'number') {
              if (!isWithinTimeThreshold || isDataStable(d.total_asset, dataCache.value.totalAsset)) {
                totalAsset.value = d.total_asset
                dataCache.value.totalAsset = d.total_asset
                console.log('AccountStore: Updated totalAsset to:', d.total_asset)
              } else {
                console.log('AccountStore: Ignoring unstable totalAsset update')
              }
            }
            
            // 更新今日盈亏
            if (typeof d.today_pnl === 'number') {
              if (!isWithinTimeThreshold || isDataStable(d.today_pnl, dataCache.value.todayPnl)) {
                todayPnl.value = d.today_pnl
                dataCache.value.todayPnl = d.today_pnl
                console.log('AccountStore: Updated todayPnl to:', d.today_pnl)
              } else {
                console.log('AccountStore: Ignoring unstable todayPnl update')
              }
            }
            
            // 其他数据直接更新
            if (typeof d.realized_pnl === 'number') realizedPnl.value = d.realized_pnl
            if (typeof d.floating_pnl === 'number') floatingPnl.value = d.floating_pnl
          }
        } else {
          // 只有当数据有效时才更新
          if (typeof d.total_asset === 'number' && d.total_asset > 0) {
            totalAsset.value = d.total_asset
            dataCache.value.totalAsset = d.total_asset
          }
          if (typeof d.today_pnl === 'number') {
            todayPnl.value = d.today_pnl
            dataCache.value.todayPnl = d.today_pnl
            console.log('AccountStore: Updated todayPnl to:', d.today_pnl)
          }
          if (typeof d.realized_pnl === 'number') realizedPnl.value = d.realized_pnl
          if (typeof d.floating_pnl === 'number') floatingPnl.value = d.floating_pnl
          if (typeof d.is_trading_time === 'boolean') isTradingTime.value = d.is_trading_time
        }
        
        // 更新缓存时间
        dataCache.value.lastUpdate = now
      }
      
      // 处理持仓消息
      if (mergedMessage.position?.data && Array.isArray(mergedMessage.position.data)) {
        // 非交易时间忽略持仓数据更新
        if (!isTradingTime.value) {
          console.log('AccountStore: Ignoring WebSocket position data update during non-trading time')
          return
        }
        
        // API静默期内也忽略持仓数据更新
        if (isInApiSilencePeriod) {
          console.log('AccountStore: Ignoring WebSocket position update during API silence period')
          return
        }
        
        // 如果API数据已加载，忽略WebSocket的初始化持仓数据（空数组）
        if (hasApiData.value) {
          // 检查是否为初始化数据（空数组）
          const isInitialData = mergedMessage.position.data.length === 0
          if (isInitialData) {
            console.log('AccountStore: Ignoring initial WebSocket position data after API data loaded')
          } else {
            // 当API数据已加载时，保留API数据中的delivery_info字段
            // 避免WebSocket数据覆盖导致交割月提示闪烁
            const updatedPositions = mergedMessage.position.data.map((wsPos: any) => {
              // 查找对应API数据中的持仓
              const apiPos = positions.value.find((p: any) => 
                p.symbol === wsPos.symbol && p.direction === wsPos.direction
              )
              
              // 如果找到对应API数据，保留其delivery_info字段
              if (apiPos && apiPos.delivery_info) {
                return {
                  ...wsPos,
                  delivery_info: apiPos.delivery_info
                }
              }
              return wsPos
            })
            
            positions.value = updatedPositions
          }
        } else {
          // API数据未加载时，直接更新
          positions.value = mergedMessage.position.data
        }
      }
    })
    
    // 清空消息队列
    messageQueue = []
  }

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
        // 将消息加入队列
        messageQueue.push(msg)
        
        // 防抖处理，合并短时间内的消息
        if (debounceTimer) {
          clearTimeout(debounceTimer)
        }
        
        debounceTimer = setTimeout(() => {
          processMessageQueue()
        }, MESSAGE_PROCESS_INTERVAL)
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
    
    // 记录API最后更新时间，进入静默期
    lastApiUpdateTs.value = now
    
    // 总是使用API数据更新，确保页面刷新时能获取到最新数据
    // 不再依赖WebSocket连接状态，因为页面刷新时WebSocket会重新连接
    if (typeof summary.total_asset === 'number') {
      totalAsset.value = summary.total_asset
      dataCache.value.totalAsset = summary.total_asset
      console.log('AccountStore: Updated asset from API')
    }
    if (typeof summary.today_pnl === 'number') {
      todayPnl.value = summary.today_pnl
      dataCache.value.todayPnl = summary.today_pnl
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
    
    // 标记API数据已加载，WebSocket初始化数据将不再覆盖
    hasApiData.value = true
    
    // 更新最后更新时间
    lastUpdateTs.value = now
    dataCache.value.lastUpdate = now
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
