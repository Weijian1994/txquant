import { ref } from 'vue'

const MIN_DELAY = 1000
const MAX_DELAY = 30000
const MAX_RECONNECT_ATTEMPTS = 10
const HEARTBEAT_INTERVAL = 30000 // 30秒心跳
const NETWORK_CHECK_INTERVAL = 5000 // 网络状态检查间隔
const RETRY_ATTEMPTS = 3 // 消息处理重试次数
const RETRY_DELAY = 1000 // 消息处理重试延迟（毫秒）

/**
 * WebSocket 连接状态
 */
export type WebSocketStatus = 'disconnected' | 'connecting' | 'connected' | 'error'

/**
 * WebSocket 自动重连（指数退避），用于首页资产/持仓推送等。
 * 使用方式：const { status, connected, connect, disconnect } = useWebSocket(url, onMessage)
 * 在 onUnmounted 时调用 disconnect()。
 */
export function useWebSocket(
  url: string,
  onMessage?: (data: unknown) => void,
  onStatusChange?: (status: WebSocketStatus) => void
) {
  const status = ref<WebSocketStatus>('disconnected')
  const connected = ref(false)
  const isOnline = ref(typeof navigator !== 'undefined' ? navigator.onLine : true)
  let ws: WebSocket | null = null
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null
  let heartbeatTimer: ReturnType<typeof setInterval> | null = null
  let networkCheckTimer: ReturnType<typeof setInterval> | null = null
  let nextDelay = MIN_DELAY
  let reconnectAttempts = 0
  let isReconnecting = false
  let networkQuality = 'good' // 网络质量：good, poor, bad

  // 发送心跳
  function sendHeartbeat() {
    if (ws?.readyState === WebSocket.OPEN) {
      try {
        ws.send(JSON.stringify({ type: 'ping' }))
      } catch (error) {
        console.error('发送心跳失败:', error)
        handleError()
      }
    }
  }

  // 启动心跳
  function startHeartbeat() {
    stopHeartbeat()
    heartbeatTimer = setInterval(sendHeartbeat, HEARTBEAT_INTERVAL)
  }

  // 停止心跳
  function stopHeartbeat() {
    if (heartbeatTimer) {
      clearInterval(heartbeatTimer)
      heartbeatTimer = null
    }
  }

  // 停止网络状态检查
  function stopNetworkCheck() {
    if (networkCheckTimer) {
      clearInterval(networkCheckTimer)
      networkCheckTimer = null
    }
  }

  // 处理错误
  function handleError() {
    if (status.value !== 'error' && reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
      status.value = 'error'
      onStatusChange?.('error')
      isReconnecting = false
    }
  }

  // 检查网络状态
  function checkNetworkStatus() {
    // 检查navigator对象是否存在（避免在SSR环境中报错）
    if (typeof navigator === 'undefined') return
    
    const online = navigator.onLine
    if (online !== isOnline.value) {
      isOnline.value = online
      console.log(`网络状态变化: ${online ? '在线' : '离线'}`)
      
      if (online) {
        console.log('网络恢复，尝试重新连接 WebSocket')
        // 无论当前状态如何，网络恢复时都尝试重新连接
        // 重置重连参数，避免之前的失败影响
        networkQuality = 'good'
        nextDelay = MIN_DELAY
        reconnectAttempts = 0
        connect()
      } else {
        networkQuality = 'bad'
        console.log('网络断开，提高重连间隔')
        // 网络断开时，提高重连间隔
        nextDelay = MAX_DELAY
      }
    }
    
    // 检测网络质量
    if (online && (navigator as any).connection) {
      const connection = (navigator as any).connection
      if (connection.downlink < 1) {
        networkQuality = 'bad'
        console.log('网络质量差，提高重连间隔')
        nextDelay = Math.min(nextDelay * 1.5, MAX_DELAY)
      } else if (connection.downlink < 5) {
        networkQuality = 'poor'
        console.log('网络质量一般，保持重连间隔')
      } else {
        networkQuality = 'good'
        console.log('网络质量良好，降低重连间隔')
        nextDelay = Math.max(nextDelay / 1.5, MIN_DELAY)
      }
    }
  }

  // 开始网络状态检查
  function startNetworkCheck() {
    stopNetworkCheck()
    networkCheckTimer = setInterval(checkNetworkStatus, NETWORK_CHECK_INTERVAL)
  }

  // 检查是否为Too many connections错误
  function isTooManyConnectionsError(error: any): boolean {
    if (error?.message) {
      return error.message.includes('Too many connections') || error.message.includes('400')
    }
    if (error?.toString) {
      return error.toString().includes('Too many connections') || error.toString().includes('400')
    }
    return false
  }

  function connect() {
    // 检查URL是否有效
    if (!url || typeof url !== 'string') {
      console.error('WebSocket URL 无效')
      handleError()
      return
    }

    // 避免重复连接
    if (ws?.readyState === WebSocket.OPEN || status.value === 'connecting') return

    // 检查网络状态
    if (typeof navigator !== 'undefined' && !navigator.onLine) {
      console.warn('网络离线，等待网络恢复后再连接')
      status.value = 'disconnected'
      onStatusChange?.('disconnected')
      isReconnecting = false
      return
    }

    // 重置状态
    status.value = 'connecting'
    onStatusChange?.('connecting')
    connected.value = false
    isReconnecting = true

    try {
      // 使用原始URL，让浏览器处理相对路径（通过Vite代理）
      ws = new WebSocket(url)
      
      ws.onopen = () => {
        console.log('WebSocket 连接成功')
        status.value = 'connected'
        connected.value = true
        onStatusChange?.('connected')
        // 重置重连参数
        nextDelay = MIN_DELAY
        reconnectAttempts = 0
        isReconnecting = false
        startHeartbeat()
        startNetworkCheck()
      }
      
      ws.onmessage = (ev) => {
        let retryCount = 0
        
        function processMessage() {
          try {
            console.log('WebSocket 接收到原始消息:', ev.data)
            const data = typeof ev.data === 'string' ? JSON.parse(ev.data) : ev.data
            console.log('WebSocket 解析后数据:', data)
            // 忽略心跳响应
            if (data?.type === 'pong') {
              console.log('WebSocket 忽略 pong 消息')
              return
            }
            console.log('WebSocket 接收到数据类型:', data?.type)
            onMessage?.(data as unknown)
          } catch (error) {
            console.error('WebSocket 消息解析失败:', error)
            if (retryCount < RETRY_ATTEMPTS) {
              retryCount++
              console.log(`WebSocket 消息处理失败，尝试重试 ${retryCount}/${RETRY_ATTEMPTS}...`)
              setTimeout(processMessage, RETRY_DELAY)
            } else {
              console.error('WebSocket 消息处理失败，已达到最大重试次数')
            }
          }
        }
        
        processMessage()
      }
      
      ws.onclose = (event) => {
        console.log('WebSocket 连接关闭:', event.code, event.reason)
        status.value = 'disconnected'
        connected.value = false
        onStatusChange?.('disconnected')
        ws = null
        stopHeartbeat()
        
        // 尝试重连
        if (reconnectTimer != null) return
        
        // 遇到400错误（Too many connections）时，增加重连延迟而不是停止
        if (event.code === 1006 && (event.reason.includes('400') || event.reason.includes('Too many connections'))) {
          console.warn('WebSocket 连接被服务器拒绝（连接数过多），增加重连延迟')
          // 增加延迟到最大值，避免频繁重连
          nextDelay = MAX_DELAY
        }
        
        if (reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
          reconnectAttempts++
          console.log(`WebSocket 尝试重连 (${reconnectAttempts}/${MAX_RECONNECT_ATTEMPTS}), 延迟: ${nextDelay}ms, 网络质量: ${networkQuality}`)
          reconnectTimer = setTimeout(() => {
            reconnectTimer = null
            connect()
            // 根据网络质量调整重连间隔
            if (networkQuality === 'bad') {
              // 网络质量差，增加重连间隔
              nextDelay = Math.min(nextDelay * 2, MAX_DELAY)
            } else if (networkQuality === 'good') {
              // 网络质量好，减少重连间隔
              nextDelay = Math.max(nextDelay / 1.5, MIN_DELAY)
            } else {
              // 网络质量一般，保持指数退避
              nextDelay = Math.min(nextDelay * 1.5, MAX_DELAY)
            }
          }, nextDelay)
        } else {
          console.error('WebSocket 重连失败，已达到最大尝试次数')
          isReconnecting = false
          handleError()
        }
      }
      
      ws.onerror = (error) => {
          console.error('WebSocket 错误:', error)
          // 检查是否为认证错误（token过期）
          if (error?.message?.includes('4001') || error?.message?.includes('token') || error?.message?.includes('auth')) {
            console.warn('WebSocket 连接被拒绝，可能是token过期')
            status.value = 'error'
            onStatusChange?.('error')
            ws = null
            stopHeartbeat()
            isReconnecting = false
            
            // 触发登录过期提示
            const event = new CustomEvent('token-expired', { detail: { source: 'websocket' } })
            window.dispatchEvent(event)
            
            return
          }
          
          // 检查是否为Too many connections错误
          if (isTooManyConnectionsError(error)) {
            console.warn('WebSocket 连接被服务器拒绝（连接数过多），增加重连延迟')
            // 增加延迟到最大值，避免频繁重连
            nextDelay = MAX_DELAY
            status.value = 'disconnected'
            onStatusChange?.('disconnected')
            ws = null
            stopHeartbeat()
            isReconnecting = false
            
            // 尝试重连
            if (reconnectTimer != null) return
            if (reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
              reconnectAttempts++
              console.log(`WebSocket 尝试重连 (${reconnectAttempts}/${MAX_RECONNECT_ATTEMPTS}), 延迟: ${nextDelay}ms`)
              reconnectTimer = setTimeout(() => {
                reconnectTimer = null
                connect()
                nextDelay = Math.min(nextDelay * 2, MAX_DELAY)
              }, nextDelay)
            }
            return
          }
          handleError()
        }
    } catch (error) {
      console.error('WebSocket 连接失败:', error)
      // 检查是否为Too many connections错误
      if (isTooManyConnectionsError(error)) {
        console.warn('WebSocket 连接被服务器拒绝（连接数过多），增加重连延迟')
        // 增加延迟到最大值，避免频繁重连
        nextDelay = MAX_DELAY
        status.value = 'error'
        onStatusChange?.('error')
        connected.value = false
      } else {
        status.value = 'error'
        onStatusChange?.('error')
        connected.value = false
      }
      
      // 尝试重连
      if (reconnectTimer != null) return
      if (reconnectAttempts < MAX_RECONNECT_ATTEMPTS) {
        reconnectAttempts++
        console.log(`WebSocket 尝试重连 (${reconnectAttempts}/${MAX_RECONNECT_ATTEMPTS}), 延迟: ${nextDelay}ms`)
        reconnectTimer = setTimeout(() => {
          reconnectTimer = null
          connect()
          nextDelay = Math.min(nextDelay * 2, MAX_DELAY)
        }, nextDelay)
      } else {
        isReconnecting = false
      }
    }
  }

  function disconnect() {
    console.log('WebSocket 断开连接')
    // 清除定时器
    if (reconnectTimer != null) {
      clearTimeout(reconnectTimer)
      reconnectTimer = null
    }
    stopHeartbeat()
    stopNetworkCheck()
    
    // 关闭连接
    if (ws) {
      try {
        ws.close(1000, 'User initiated disconnect')
      } catch (error) {
        console.error('关闭 WebSocket 连接失败:', error)
      }
      ws = null
    }
    
    // 重置状态
    status.value = 'disconnected'
    connected.value = false
    isReconnecting = false
    onStatusChange?.('disconnected')
    reconnectAttempts = 0
  }

  return { status, connected, connect, disconnect }
}

/**
 * 构建带 token 的 WS URL（使用相对路径，依赖 vite proxy /ws 或生产环境同源）
 */
export function buildWsUrl(token: string): string {
  if (!token) {
    console.error('WebSocket token 为空')
    return ''
  }
  
  try {
    // 使用相对路径，这样会通过 Vite 代理连接到后端
    return `/ws?token=${encodeURIComponent(token)}`
  } catch (error) {
    console.error('构建 WebSocket URL 失败:', error)
    return ''
  }
}
