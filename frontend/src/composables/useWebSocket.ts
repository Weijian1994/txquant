import { ref, onUnmounted } from 'vue'

const MIN_DELAY = 1000
const MAX_DELAY = 30000

/**
 * WebSocket 自动重连（指数退避），用于首页资产/持仓推送等。
 * 使用方式：const { connected, connect, disconnect } = useWebSocket(url, onMessage)
 * 在 onUnmounted 时调用 disconnect()。
 */
export function useWebSocket(
  url: string,
  onMessage?: (data: unknown) => void
) {
  const connected = ref(false)
  let ws: WebSocket | null = null
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null
  let nextDelay = MIN_DELAY

  function connect() {
    if (ws?.readyState === WebSocket.OPEN) return
    ws = new WebSocket(url)
    ws.onopen = () => {
      connected.value = true
      nextDelay = MIN_DELAY
    }
    ws.onmessage = (ev) => {
      try {
        const data = typeof ev.data === 'string' ? JSON.parse(ev.data) : ev.data
        onMessage?.(data)
      } catch {
        // ignore parse error
      }
    }
    ws.onclose = () => {
      connected.value = false
      ws = null
      if (reconnectTimer != null) return
      reconnectTimer = setTimeout(() => {
        reconnectTimer = null
        connect()
        nextDelay = Math.min(nextDelay * 2, MAX_DELAY)
      }, nextDelay)
    }
    ws.onerror = () => {
      // onclose 会随后触发，由 onclose 统一重连
    }
  }

  function disconnect() {
    if (reconnectTimer != null) {
      clearTimeout(reconnectTimer)
      reconnectTimer = null
    }
    if (ws) {
      ws.close()
      ws = null
    }
    connected.value = false
  }

  onUnmounted(() => disconnect())

  return { connected, connect, disconnect }
}

/**
 * 构建带 token 的 WS URL（与当前页面同源，依赖 vite proxy /ws 或生产环境同源）
 */
export function buildWsUrl(token: string): string {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const host = window.location.host
  return `${protocol}//${host}/ws?token=${encodeURIComponent(token)}`
}
