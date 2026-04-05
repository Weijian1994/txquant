import { ref, onMounted, onUnmounted } from 'vue'

// 检查是否为开发环境
const isDev = import.meta.env.DEV

// 节流函数
function throttle<T extends (...args: any[]) => any>(func: T, delay: number): (...args: Parameters<T>) => void {
  let lastCall = 0
  return (...args: Parameters<T>) => {
    const now = Date.now()
    if (now - lastCall >= delay) {
      lastCall = now
      func(...args)
    }
  }
}

/**
 * 性能监控组合式函数
 * 提供页面加载和网络请求性能监控
 */
export function usePerformance() {
  // 性能指标
  const performanceData = ref({
    navigationStart: 0,
    loadEventEnd: 0,
    domContentLoadedEventEnd: 0,
    totalLoadTime: 0,
    domLoadTime: 0,
    networkRequests: [] as Array<{
      url: string
      method: string
      startTime: number
      endTime: number
      duration: number
      status: number
      size: number
    }>
  })
  
  // 网络请求监控
  let originalFetch: typeof fetch
  let originalXHR: typeof XMLHttpRequest
  
  /**
   * 初始化性能监控
   */
  function initPerformanceMonitoring() {
    // 记录导航开始时间
    performanceData.value.navigationStart = performance.now()
    
    // 监听页面加载完成事件
    window.addEventListener('load', () => {
      performanceData.value.loadEventEnd = performance.now()
      performanceData.value.totalLoadTime = performanceData.value.loadEventEnd - performanceData.value.navigationStart
      if (isDev) {
        console.log('页面加载总时间:', performanceData.value.totalLoadTime.toFixed(2), 'ms')
      }
    })
    
    // 监听DOM加载完成事件
    window.addEventListener('DOMContentLoaded', () => {
      performanceData.value.domContentLoadedEventEnd = performance.now()
      performanceData.value.domLoadTime = performanceData.value.domContentLoadedEventEnd - performanceData.value.navigationStart
      if (isDev) {
        console.log('DOM加载时间:', performanceData.value.domLoadTime.toFixed(2), 'ms')
      }
    })
    
    // 仅在开发环境启用网络请求监控
    if (isDev) {
      // 监控fetch请求
      monitorFetch()
      
      // 监控XMLHttpRequest请求
      monitorXHR()
    }
  }
  
  /**
   * 监控fetch请求
   */
  function monitorFetch() {
    originalFetch = window.fetch
    
    // 节流处理网络请求记录
    const throttledLog = throttle((message: string) => {
      console.log(message)
    }, 100)
    
    window.fetch = async function (...args) {
      const url = args[0].toString()
      const method = args[1]?.method || 'GET'
      const startTime = performance.now()
      
      try {
        const response = await originalFetch.apply(this, args)
        const endTime = performance.now()
        const duration = endTime - startTime
        
        // 使用Content-Length头估算大小，避免克隆响应
        const contentLength = response.headers.get('Content-Length')
        const size = contentLength ? parseInt(contentLength, 10) : 0
        
        performanceData.value.networkRequests.push({
          url,
          method,
          startTime,
          endTime,
          duration,
          status: response.status,
          size
        })
        
        // 使用节流函数减少控制台输出频率
        throttledLog(`Fetch请求 [${method}] ${url}: ${duration.toFixed(2)}ms, ${size} bytes, status: ${response.status}`)
        
        return response
      } catch (error) {
        const endTime = performance.now()
        const duration = endTime - startTime
        
        performanceData.value.networkRequests.push({
          url,
          method,
          startTime,
          endTime,
          duration,
          status: 0,
          size: 0
        })
        
        throttledLog(`Fetch请求失败 [${method}] ${url}: ${duration.toFixed(2)}ms`)
        throw error
      }
    }
  }
  
  /**
   * 监控XMLHttpRequest请求
   */
  function monitorXHR() {
    originalXHR = window.XMLHttpRequest
    
    // 节流处理网络请求记录
    const throttledLog = throttle((message: string) => {
      console.log(message)
    }, 100)
    
    window.XMLHttpRequest = function (...args) {
      const xhr = new originalXHR(...args)
      const originalOpen = xhr.open
      const originalSend = xhr.send
      let url = ''
      let method = ''
      let startTime = 0
      
      xhr.open = function (openMethod, openUrl) {
        method = openMethod
        url = openUrl
        originalOpen.apply(this, arguments)
      }
      
      xhr.send = function (...sendArgs) {
        startTime = performance.now()
        
        xhr.onloadend = function () {
          const endTime = performance.now()
          const duration = endTime - startTime
          // 尝试从响应头获取Content-Length
          let size = 0
          try {
            const contentLength = xhr.getResponseHeader('Content-Length')
            size = contentLength ? parseInt(contentLength, 10) : (xhr.responseText ? new Blob([xhr.responseText]).size : 0)
          } catch (e) {
            // 忽略获取响应头的错误
            size = xhr.responseText ? new Blob([xhr.responseText]).size : 0
          }
          
          performanceData.value.networkRequests.push({
            url,
            method,
            startTime,
            endTime,
            duration,
            status: xhr.status,
            size
          })
          
          // 使用节流函数减少控制台输出频率
          throttledLog(`XHR请求 [${method}] ${url}: ${duration.toFixed(2)}ms, ${size} bytes, status: ${xhr.status}`)
        }
        
        originalSend.apply(this, sendArgs)
      }
      
      return xhr
    }
  }
  
  /**
   * 获取性能报告
   * @returns 性能报告对象
   */
  function getPerformanceReport() {
    const report = {
      navigationStart: performanceData.value.navigationStart,
      loadEventEnd: performanceData.value.loadEventEnd,
      domContentLoadedEventEnd: performanceData.value.domContentLoadedEventEnd,
      totalLoadTime: performanceData.value.totalLoadTime,
      domLoadTime: performanceData.value.domLoadTime,
      networkRequests: performanceData.value.networkRequests,
      slowRequests: performanceData.value.networkRequests.filter(req => req.duration > 1000),
      totalRequests: performanceData.value.networkRequests.length,
      totalRequestTime: performanceData.value.networkRequests.reduce((sum, req) => sum + req.duration, 0),
      totalRequestSize: performanceData.value.networkRequests.reduce((sum, req) => sum + req.size, 0)
    }
    
    return report
  }
  
  /**
   * 打印性能报告
   */
  function printPerformanceReport() {
    const report = getPerformanceReport()
    console.log('=== 性能报告 ===')
    console.log(`页面加载总时间: ${report.totalLoadTime.toFixed(2)}ms`)
    console.log(`DOM加载时间: ${report.domLoadTime.toFixed(2)}ms`)
    console.log(`总请求数: ${report.totalRequests}`)
    console.log(`总请求时间: ${report.totalRequestTime.toFixed(2)}ms`)
    console.log(`总请求大小: ${(report.totalRequestSize / 1024).toFixed(2)}KB`)
    
    if (report.slowRequests.length > 0) {
      console.log('\n=== 慢请求 ===')
      report.slowRequests.forEach(req => {
        console.log(`${req.method} ${req.url}: ${req.duration.toFixed(2)}ms`)
      })
    }
  }
  
  /**
   * 清理性能监控
   */
  function cleanupPerformanceMonitoring() {
    if (originalFetch) {
      window.fetch = originalFetch
    }
    if (originalXHR) {
      window.XMLHttpRequest = originalXHR
    }
  }
  
  // 组件挂载时初始化性能监控
  onMounted(() => {
    initPerformanceMonitoring()
  })
  
  // 组件卸载时清理性能监控
  onUnmounted(() => {
    cleanupPerformanceMonitoring()
  })
  
  return {
    performanceData,
    getPerformanceReport,
    printPerformanceReport
  }
}
