import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { useWebSocket, buildWsUrl, type WebSocketStatus } from '../composables/useWebSocket'
import { useUserStore } from './user'

// TypeScript 接口定义

// 账户数据接口
export interface AccountData {
  total_asset: number
  static_balance: number
  today_pnl: number
  realized_pnl: number
  floating_pnl: number
  is_trading_time: boolean
  seq?: number
}

// 持仓数据接口
export interface PositionData {
  symbol: string
  direction: string
  volume: number
  entry_price: number
  current_price: number
  unrealized_pnl: number
  delivery_info?: any
}

// WebSocket 消息接口
export interface WebSocketMessage {
  type: string
  data: AccountData | PositionData[] | any
}

// 合并后的消息接口
export interface MergedMessage {
  account?: WebSocketMessage
  position?: WebSocketMessage
  status?: WebSocketMessage
}

export const useAccountStore = defineStore('account', () => {
  const userStore = useUserStore()
  
  // 账户状态
  const totalAsset = ref(0)
  const todayPnl = ref(0)
  const realizedPnl = ref(0)
  const floatingPnl = ref(0)
  const dataStatus = ref<'ok' | 'unavailable' | 'local' >('ok')
  const dataNote = ref('')
  const isTradingTime = ref(false)
  const lastUpdateTs = ref(0)
  const positions = ref<PositionData[]>([])
  const wsStatus = ref<WebSocketStatus>('disconnected')
  // API数据加载标志，用于处理WebSocket初始化数据闪烁问题
  const hasApiData = ref(false)
  // WebSocket 连接状态监控
  const wsErrorCount = ref(0)
  const MAX_WS_ERRORS = 3 // 最大错误次数
  const wsLastConnectedTime = ref(0) // 上次连接成功时间
  const WS_TIMEOUT = 30000 // WebSocket 超时时间（毫秒）
  // API最后更新时间戳 - 用于避免API和WebSocket数据冲突
  const lastApiUpdateTs = ref(0)
  // API更新后的静默期（毫秒） - 这段时间内忽略WebSocket数据更新
  // 专业期货软件交易数据更新频率为3-5秒，设置为2000ms保持数据一致性的同时减少延迟
  const API_SILENCE_PERIOD = 2000
  
  // 数据缓存，用于短时间内数据一致性检查
  const dataCache = ref({
    totalAsset: 0,
    todayPnl: 0,
    lastUpdate: 0,
    // 为不同类型的数据设置不同的缓存时间
    cacheTimes: {
      totalAsset: 0,
      todayPnl: 0,
      positions: 0
    }
  })
  
  // 数据更新阈值（毫秒） - 为不同类型的数据设置不同的更新阈值
  const DATA_UPDATE_THRESHOLDS = {
    totalAsset: 500,  // 总资产更新频率较高
    todayPnl: 1000,   // 今日盈亏更新频率适中
    positions: 300    // 持仓数据更新频率最高
  }
  
  // 数据变化阈值（百分比） - 为不同类型的数据设置不同的变化阈值
  const DATA_CHANGE_THRESHOLDS = {
    totalAsset: 0.001,  // 总资产变化阈值较低，提高敏感度
    todayPnl: 0.01,     // 今日盈亏变化阈值适中
    positions: 0.0001   // 持仓数据变化阈值最低，提高敏感度
  }
  
  // WebSocket 实例
  let wsInstance: ReturnType<typeof useWebSocket> | null = null
  let lastWsAccountSeq = 0
  // 消息队列，用于批量处理
  let messageQueue: WebSocketMessage[] = []
  // 防抖定时器
  let debounceTimer: ReturnType<typeof setTimeout> | null = null
  // 消息处理间隔（毫秒） - 与后端1秒更新频率匹配
  const MESSAGE_PROCESS_INTERVAL = 200
  // 消息队列最大长度，避免消息积压
  const MESSAGE_QUEUE_MAX_LENGTH = 50
  
  const wsUrl = computed(() => buildWsUrl(userStore.token || ''))

  // 检查数据是否稳定
  function isDataStable(newValue: number, oldValue: number, dataType: keyof typeof DATA_CHANGE_THRESHOLDS): boolean {
    // 避免除以0
    if (oldValue === 0) return newValue === 0
    // 计算变化百分比
    const changePercent = Math.abs((newValue - oldValue) / oldValue)
    return changePercent <= DATA_CHANGE_THRESHOLDS[dataType]
  }

  function isFiniteNumber(v: unknown): v is number {
    return typeof v === 'number' && Number.isFinite(v)
  }

  // 全局错误处理函数
  function handleError(error: any, context: string) {
    console.error(`AccountStore: Error in ${context}:`, error)
    // 可以在这里添加错误上报逻辑
  }

  // 保存数据到 localStorage
  function saveToLocalStorage() {
    try {
      const dataToSave = {
        totalAsset: totalAsset.value,
        todayPnl: todayPnl.value,
        realizedPnl: realizedPnl.value,
        floatingPnl: floatingPnl.value,
        isTradingTime: isTradingTime.value,
        lastUpdateTs: lastUpdateTs.value,
        dataCache: dataCache.value,
        lastWsAccountSeq: lastWsAccountSeq
      }
      localStorage.setItem('accountStore', JSON.stringify(dataToSave))
      console.log('AccountStore: Data saved to localStorage')
    } catch (error) {
      handleError(error, 'saving to localStorage')
    }
  }

  // 从 localStorage 加载数据
  function loadFromLocalStorage() {
    try {
      const savedData = localStorage.getItem('accountStore')
      if (savedData) {
        const parsedData = JSON.parse(savedData)
        totalAsset.value = parsedData.totalAsset || 0
        todayPnl.value = parsedData.todayPnl || 0
        realizedPnl.value = parsedData.realizedPnl || 0
        floatingPnl.value = parsedData.floatingPnl || 0
        isTradingTime.value = parsedData.isTradingTime || false
        lastUpdateTs.value = parsedData.lastUpdateTs || 0
        if (parsedData.dataCache) {
          dataCache.value = parsedData.dataCache
        }
        if (parsedData.lastWsAccountSeq) {
          lastWsAccountSeq = parsedData.lastWsAccountSeq
        }
        console.log('AccountStore: Data loaded from localStorage')
      }
    } catch (error) {
      handleError(error, 'loading from localStorage')
    }
  }

  // 初始化时从 localStorage 加载数据
  loadFromLocalStorage()

  // WebSocket 超时检查
  let wsTimeoutTimer: ReturnType<typeof setInterval> | null = null
  
  function startWsTimeoutCheck() {
    // 清除之前的定时器
    if (wsTimeoutTimer) {
      clearInterval(wsTimeoutTimer)
    }
    
    // 每 10 秒检查一次 WebSocket 连接状态
    wsTimeoutTimer = setInterval(() => {
      const now = Date.now()
      // 检查是否超过超时时间且当前状态为连接中
      if (wsStatus.value === 'connected' && now - wsLastConnectedTime.value > WS_TIMEOUT) {
        console.error('AccountStore: WebSocket connection timeout, reconnecting...')
        // 重新连接
        if (wsInstance) {
          wsInstance.disconnect()
          wsInstance.connect()
        }
      }
    }, 10000)
  }

  // 启动 WebSocket 超时检查
  startWsTimeoutCheck()

  // 处理账户消息
  function processAccountMessage(data: AccountData, now: number, isInApiSilencePeriod: boolean) {
    try {
      const d = data
      lastUpdateTs.value = now

      if (typeof d.is_trading_time === 'boolean') isTradingTime.value = d.is_trading_time

      // 非交易时间也需要更新数据，只是更新频率可以降低
      if (!d.is_trading_time) {
        console.log('AccountStore: Updating account data during non-trading time')
        // 非交易时间仍然更新数据，只是记录日志
      }

      if (isFiniteNumber(d?.seq)) {
        console.log("🚀 ~ processAccountMessage ~ d, lastWsAccountSeq:", d, lastWsAccountSeq)
        if (d.seq <= lastWsAccountSeq) {
          console.log('AccountStore: Ignoring duplicate or out-of-order message')
          // 不直接返回，继续处理持仓消息
        } else {
          lastWsAccountSeq = d.seq
        }
      }
      
      // 如果API数据已加载，忽略WebSocket的初始化数据（默认值10,000,000）
      console.log("🚀 ~ processAccountMessage ~ hasApiData.value:", hasApiData.value)
      if (hasApiData.value) {
        // 检查是否为初始化数据（默认值）
        const isInitialData = (d.total_asset === 10000000 || d.static_balance === 10000000)
        if (isInitialData) {
          console.log('AccountStore: Ignoring initial WebSocket data after API data loaded')
        } else if (isInApiSilencePeriod) {
          console.log('AccountStore: Ignoring WebSocket update during API silence period')
          // 静默期内只更新交易时间状态
        } else {
          // 检查数据是否有效
          const isInvalidData = (d.total_asset <= 0 || isNaN(d.total_asset)) || (d.static_balance <= 0 || isNaN(d.static_balance))
          if (!isInvalidData) {
            // 更新总资产 - 使用 total_asset（TQSDK已计算好）
            if (typeof d.total_asset === 'number') {
              // 只有当数据稳定时才更新
              if (isDataStable(d.total_asset, dataCache.value.totalAsset, 'totalAsset')) {
                totalAsset.value = d.total_asset
                dataCache.value.totalAsset = d.total_asset
                dataCache.value.cacheTimes.totalAsset = now
                console.log('AccountStore: Updated totalAsset to:', d.total_asset)
              } else {
                console.log('AccountStore: Ignoring unstable totalAsset update:', d.total_asset, 'vs', dataCache.value.totalAsset)
              }
            } else if (typeof d.static_balance === 'number') {
              // 兼容：如果 total_asset 不存在，使用 static_balance
              if (isDataStable(d.static_balance, dataCache.value.totalAsset, 'totalAsset')) {
                totalAsset.value = d.static_balance
                dataCache.value.totalAsset = d.static_balance
                dataCache.value.cacheTimes.totalAsset = now
                console.log('AccountStore: Updated totalAsset to:', d.static_balance)
              } else {
                console.log('AccountStore: Ignoring unstable totalAsset update:', d.static_balance, 'vs', dataCache.value.totalAsset)
              }
            }
            
            // 更新今日盈亏
            if (typeof d.today_pnl === 'number') {
              if (isDataStable(d.today_pnl, dataCache.value.todayPnl, 'todayPnl')) {
                todayPnl.value = d.today_pnl
                dataCache.value.todayPnl = d.today_pnl
                dataCache.value.cacheTimes.todayPnl = now
                console.log('AccountStore: Updated todayPnl to:', d.today_pnl)
              } else {
                console.log('AccountStore: Ignoring unstable todayPnl update:', d.today_pnl, 'vs', dataCache.value.todayPnl)
              }
            }
            
            // 其他数据直接更新
            if (typeof d.realized_pnl === 'number') realizedPnl.value = d.realized_pnl
            if (typeof d.floating_pnl === 'number') floatingPnl.value = d.floating_pnl
          }
        }
      } else {
        // 只有当数据有效时才更新
        if (typeof d.total_asset === 'number' && d.total_asset > 0) {
          totalAsset.value = d.total_asset
          dataCache.value.totalAsset = d.total_asset
        } else if (typeof d.static_balance === 'number' && d.static_balance > 0) {
          totalAsset.value = d.static_balance
          dataCache.value.totalAsset = d.static_balance
        }
        if (typeof d.today_pnl === 'number') {
          todayPnl.value = d.today_pnl
          dataCache.value.todayPnl = d.today_pnl
          console.log('AccountStore: Updated todayPnl to:', d.today_pnl)
        }
        if (typeof d.realized_pnl === 'number') realizedPnl.value = d.realized_pnl
        if (typeof d.floating_pnl === 'number') floatingPnl.value = d.floating_pnl
      }
      
      // 更新缓存时间
      dataCache.value.lastUpdate = now
      
      // 保存数据到 localStorage
      saveToLocalStorage()
    } catch (error) {
      handleError(error, 'processAccountMessage')
    }
  }

  // 处理持仓消息
  function processPositionMessage(data: PositionData[]) {
    try {
      if (data && Array.isArray(data)) {
        // 非交易时间也更新持仓数据，因为夜盘也需要更新
        // if (!isTradingTime.value) {
        //   console.log('AccountStore: Ignoring WebSocket position data update during non-trading time')
        //   return
        // }
        
        // 持仓数据不受API静默期限制，因为价格更新很重要
        // if (isInApiSilencePeriod) {
        //   console.log('AccountStore: Ignoring WebSocket position update during API silence period')
        //   return
        // }
        
        // 如果API数据已加载，忽略WebSocket的初始化持仓数据（空数组）
        console.log("🚀 ~ processPositionMessage ~ hasApiData.value:", hasApiData.value)
        if (hasApiData.value) {
            // 检查是否为初始化数据（空数组）
            const isInitialData = data.length === 0
            if (isInitialData) {
                console.log('AccountStore: Ignoring initial WebSocket position data after API data loaded')
            } else {
                // 当API数据已加载时，保留API数据中的delivery_info字段
                // 避免WebSocket数据覆盖导致交割月提示闪烁
                const updatedPositions = data.map((wsPos: any) => {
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
                
                // 检查持仓数据是否在时间阈值内
                const now = Date.now()
                const isWithinTimeThreshold = now - dataCache.value.cacheTimes.positions < DATA_UPDATE_THRESHOLDS.positions
                if (!isWithinTimeThreshold) {
                  positions.value = updatedPositions
                  dataCache.value.cacheTimes.positions = now
                  console.log("🚀 ~ processPositionMessage ~ updatedPositions:", updatedPositions)
                } else {
                  console.log('AccountStore: Ignoring position update within time threshold')
                }
            }
        } else {
            // API数据未加载时，只有当WebSocket数据非空时才更新
            if (data && data.length > 0) {
                // 检查持仓数据是否在时间阈值内
                const now = Date.now()
                const isWithinTimeThreshold = now - dataCache.value.cacheTimes.positions < DATA_UPDATE_THRESHOLDS.positions
                if (!isWithinTimeThreshold) {
                  positions.value = data
                  dataCache.value.cacheTimes.positions = now
                  console.log('AccountStore: Updated positions from WebSocket (API data not loaded)')
                } else {
                  console.log('AccountStore: Ignoring position update within time threshold (API data not loaded)')
                }
            } else {
                console.log('AccountStore: Ignoring empty WebSocket position data (API data not loaded)')
            }
        }
        
        // 保存数据到 localStorage
        saveToLocalStorage()
      }
    } catch (error) {
      handleError(error, 'processPositionMessage')
    }
  }

  // 批量处理消息
  function processMessageQueue() {
    let retryCount = 0
    const MAX_RETRY_ATTEMPTS = 3
    const RETRY_DELAY = 1000
    
    function processWithRetry() {
      try {
        console.log("🚀 ~ processMessageQueue ~ messageQueue.length:", messageQueue.length)
        if (messageQueue.length === 0) return
        
        // 使用 Map 存储不同类型的消息，提高合并效率
        const messageMap = new Map<string, WebSocketMessage>()
        messageQueue.forEach(msg => {
          if (msg?.type) {
            messageMap.set(msg.type, msg)
          }
        })

        // 合并消息
        const mergedMessage: MergedMessage = {
          account: messageMap.get('account'),
          position: messageMap.get('position'),
          status: messageMap.get('status')
        }
        
        // 使用requestAnimationFrame优化UI更新
        requestAnimationFrame(() => {
          try {
            const now = Date.now()
            console.log("🚀 ~ processMessageQueue ~ now:", now)
            
            // 检查是否在API静默期内
            const isInApiSilencePeriod = now - lastApiUpdateTs.value < API_SILENCE_PERIOD
            
            // 处理账户消息
            if (mergedMessage.account?.data) {
              processAccountMessage(mergedMessage.account.data, now, isInApiSilencePeriod)
            }
            
            // 处理持仓消息
            if (mergedMessage.position?.data) {
              processPositionMessage(mergedMessage.position.data)
            }
          } catch (error) {
            handleError(error, 'requestAnimationFrame callback')
          }
        })
        
        // 清空消息队列
        messageQueue = []
      } catch (error) {
        handleError(error, 'processMessageQueue')
        if (retryCount < MAX_RETRY_ATTEMPTS) {
          retryCount++
          console.log(`消息处理失败，尝试重试 ${retryCount}/${MAX_RETRY_ATTEMPTS}...`)
          setTimeout(processWithRetry, RETRY_DELAY)
        } else {
          console.error('消息处理失败，已达到最大重试次数')
          // 确保即使出现错误也会清空消息队列
          messageQueue = []
        }
      }
    }
    
    processWithRetry()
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
    
    console.log("🚀 ~ connect ~ userStore.token:", userStore.token)
    if (!userStore.token) return
    
    console.log('AccountStore: Establishing new WebSocket connection...')
    wsInstance = useWebSocket(
      wsUrl.value,
      (msg: unknown) => {
        console.log('AccountStore: Received message:', msg)
        // 检查消息队列长度，避免消息积压
        if (messageQueue.length >= MESSAGE_QUEUE_MAX_LENGTH) {
          console.log('AccountStore: Message queue full, clearing old messages')
          // 清空队列，只保留最新的消息
          messageQueue = []
        }
        // 将消息加入队列
        messageQueue.push(msg as WebSocketMessage)
        
        // 防抖处理，合并短时间内的消息
        if (debounceTimer) {
          clearTimeout(debounceTimer)
        }
        
        debounceTimer = setTimeout(() => {
          console.log(10086);
          processMessageQueue()
        }, MESSAGE_PROCESS_INTERVAL)
      },
      (status: WebSocketStatus) => {
        console.log('AccountStore: WebSocket status changed:', status)
        wsStatus.value = status
        
        if (status === 'connected') {
          // 连接成功，重置错误计数和更新连接时间
          wsErrorCount.value = 0
          wsLastConnectedTime.value = Date.now()
          console.log('AccountStore: WebSocket connected successfully')
        } else if (status === 'error') {
          // 连接错误，增加错误计数
          wsErrorCount.value++
          console.log(`AccountStore: WebSocket error, error count: ${wsErrorCount.value}`)
          
          // 检查是否达到最大错误次数
          if (wsErrorCount.value >= MAX_WS_ERRORS) {
            console.error('AccountStore: WebSocket error count exceeded maximum, please check network connection')
            // 这里可以添加告警逻辑，例如显示通知
          }
        } else if (status === 'disconnected') {
          console.log('AccountStore: WebSocket disconnected')
        }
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

    const desiredMode = summary?.desired_mode
    const executorConnected = summary?.executor_connected
    const apiDataSource = summary?.data_source
    // 当数据不可用或实盘模式未连接时，标记为不可用
    // 注意：executorConnected可能为null，需要处理
    const isRealModeDisconnected = desiredMode === 'real' && !executorConnected // 处理false或null/undefined
    const unavailable = apiDataSource === 'unavailable' || isRealModeDisconnected
    dataStatus.value = unavailable ? 'unavailable' : 'ok'
    dataNote.value = typeof summary?.note === 'string' ? summary.note : ''
    
    // 总是使用API数据更新，确保页面刷新时能获取到最新数据
    // 不再依赖WebSocket连接状态，因为页面刷新时WebSocket会重新连接
    // 注意：后端返回的 total_asset 已经是正确的总资产（TQSDK的balance已包含浮动盈亏）
    if (unavailable) {
      totalAsset.value = 0
      todayPnl.value = 0
      realizedPnl.value = 0
      floatingPnl.value = 0
    } else if (typeof summary.total_asset === 'number') {
      totalAsset.value = summary.total_asset
      dataCache.value.totalAsset = summary.total_asset
      console.log('AccountStore: Updated asset from API, total_asset:', summary.total_asset)
    } else if (typeof summary.static_balance === 'number') {
      // 兼容：如果 total_asset 不存在，使用 static_balance
      totalAsset.value = summary.static_balance
      dataCache.value.totalAsset = summary.static_balance
      console.log('AccountStore: Updated asset from API, static_balance:', summary.static_balance)
    }
    if (!unavailable && typeof summary.today_pnl === 'number') {
      todayPnl.value = summary.today_pnl
      dataCache.value.todayPnl = summary.today_pnl
      console.log('AccountStore: Updated todayPnl to:', summary.today_pnl)
    }
    if (!unavailable && typeof summary.realized_pnl === 'number') {
      realizedPnl.value = summary.realized_pnl
    }
    if (!unavailable && typeof summary.floating_pnl === 'number') {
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
    
    // 保存数据到 localStorage
    saveToLocalStorage()
  }

  return {
    totalAsset,
    todayPnl,
    realizedPnl,
    floatingPnl,
    dataStatus,
    dataNote,
    isTradingTime,
    positions,
    wsStatus,
    connect,
    disconnect,
    updateFromApi,
    lastUpdateTs
  }
})
