import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount } from '@vue/test-utils'
import { defineComponent } from 'vue'
import { usePerformance } from './usePerformance'

// 模拟 performance API
const mockPerformance = {
  now: vi.fn(() => Date.now()),
  getEntriesByType: vi.fn(() => []),
}

Object.defineProperty(window, 'performance', {
  value: mockPerformance,
  writable: true,
})

// 模拟 fetch API
const mockFetch = vi.fn()
Object.defineProperty(window, 'fetch', {
  value: mockFetch,
  writable: true,
})

// 模拟 XMLHttpRequest
class MockXMLHttpRequest {
  open = vi.fn()
  send = vi.fn()
  onloadend = null
  status = 200
  responseText = 'test response'
  getResponseHeader = vi.fn((header) => header === 'Content-Length' ? '123' : null)
}

Object.defineProperty(window, 'XMLHttpRequest', {
  value: MockXMLHttpRequest,
  writable: true,
})

describe('usePerformance', () => {
  function mountUsePerformance() {
    let exposed: ReturnType<typeof usePerformance> | null = null
    const wrapper = mount(defineComponent({
      name: 'TestUsePerformance',
      setup() {
        exposed = usePerformance()
        return () => null
      },
    }))
    return { wrapper, exposed: exposed as ReturnType<typeof usePerformance> }
  }

  beforeEach(() => {
    vi.clearAllMocks()
    // 模拟开发环境
    import.meta.env.DEV = true
  })

  afterEach(() => {
    // 恢复环境变量
    import.meta.env.DEV = false
  })

  it('should return performance data and methods', () => {
    const { wrapper, exposed } = mountUsePerformance()
    const { performanceData, getPerformanceReport, printPerformanceReport } = exposed
    
    expect(typeof performanceData.value.navigationStart).toBe('number')
    expect(performanceData.value.navigationStart).toBeGreaterThanOrEqual(0)
    expect(performanceData.value.loadEventEnd).toBe(0)
    expect(performanceData.value.domContentLoadedEventEnd).toBe(0)
    expect(performanceData.value.totalLoadTime).toBe(0)
    expect(performanceData.value.domLoadTime).toBe(0)
    expect(performanceData.value.networkRequests).toEqual([])
    expect(typeof getPerformanceReport).toBe('function')
    expect(typeof printPerformanceReport).toBe('function')
    wrapper.unmount()
  })

  it('should generate performance report', () => {
    const { wrapper, exposed } = mountUsePerformance()
    const { performanceData, getPerformanceReport } = exposed
    
    // 设置一些模拟数据
    performanceData.value.navigationStart = 1000
    performanceData.value.loadEventEnd = 2000
    performanceData.value.domContentLoadedEventEnd = 1500
    performanceData.value.totalLoadTime = 1000
    performanceData.value.domLoadTime = 500
    performanceData.value.networkRequests = [
      {
        url: 'https://example.com/api',
        method: 'GET',
        startTime: 1100,
        endTime: 1300,
        duration: 200,
        status: 200,
        size: 123
      },
      {
        url: 'https://example.com/api/slow',
        method: 'POST',
        startTime: 1400,
        endTime: 2000,
        duration: 600,
        status: 200,
        size: 456
      }
    ]
    
    const report = getPerformanceReport()
    
    expect(report.totalLoadTime).toBe(1000)
    expect(report.domLoadTime).toBe(500)
    expect(report.totalRequests).toBe(2)
    expect(report.totalRequestTime).toBe(800)
    expect(report.totalRequestSize).toBe(579)
    expect(report.slowRequests.length).toBe(0) // 没有超过1000ms的请求
    wrapper.unmount()
  })

  it('should identify slow requests', () => {
    const { wrapper, exposed } = mountUsePerformance()
    const { performanceData, getPerformanceReport } = exposed
    
    // 设置包含慢请求的模拟数据
    performanceData.value.networkRequests = [
      {
        url: 'https://example.com/api/slow',
        method: 'GET',
        startTime: 1000,
        endTime: 2500,
        duration: 1500,
        status: 200,
        size: 123
      }
    ]
    
    const report = getPerformanceReport()
    
    expect(report.slowRequests.length).toBe(1)
    expect(report.slowRequests[0].url).toBe('https://example.com/api/slow')
    expect(report.slowRequests[0].duration).toBe(1500)
    wrapper.unmount()
  })

  it('should print performance report', () => {
    const { wrapper, exposed } = mountUsePerformance()
    const { performanceData, printPerformanceReport } = exposed
    const consoleLogSpy = vi.spyOn(console, 'log').mockImplementation(() => {})
    
    // 设置一些模拟数据
    performanceData.value.totalLoadTime = 1000
    performanceData.value.domLoadTime = 500
    performanceData.value.networkRequests = [
      {
        url: 'https://example.com/api',
        method: 'GET',
        startTime: 1100,
        endTime: 1300,
        duration: 200,
        status: 200,
        size: 123
      }
    ]
    
    printPerformanceReport()
    
    expect(consoleLogSpy).toHaveBeenCalledWith('=== 性能报告 ===')
    expect(consoleLogSpy).toHaveBeenCalledWith('页面加载总时间: 1000.00ms')
    expect(consoleLogSpy).toHaveBeenCalledWith('DOM加载时间: 500.00ms')
    expect(consoleLogSpy).toHaveBeenCalledWith('总请求数: 1')
    
    consoleLogSpy.mockRestore()
    wrapper.unmount()
  })
})
