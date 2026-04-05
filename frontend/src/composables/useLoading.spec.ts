import { describe, it, expect, vi, beforeEach } from 'vitest'
import { useLoading } from './useLoading'
import { showToast } from 'vant'

vi.mock('vant', () => ({
  showToast: vi.fn(() => ({
    close: vi.fn()
  })),
}))

describe('useLoading', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('should return loading state and methods', () => {
    const { isLoading, showLoading, hideLoading, withLoading } = useLoading()
    
    expect(isLoading.value).toBe(false)
    expect(typeof showLoading).toBe('function')
    expect(typeof hideLoading).toBe('function')
    expect(typeof withLoading).toBe('function')
  })

  it('should show toast loading', () => {
    const { isLoading, showLoading } = useLoading()
    
    showLoading({ message: '处理中...', type: 'toast' })
    
    expect(isLoading.value).toBe(true)
    expect(showToast).toHaveBeenCalledWith({
      message: '处理中...',
      forbidClick: true,
      duration: 0
    })
  })

  it('should show fullscreen loading', () => {
    const { isLoading, showLoading } = useLoading()
    
    showLoading({ message: '加载中...', type: 'fullscreen' })
    
    expect(isLoading.value).toBe(true)
    // fullscreen 类型不会调用 showToast
    expect(showToast).not.toHaveBeenCalled()
  })

  it('should hide loading', () => {
    const { isLoading, showLoading, hideLoading } = useLoading()
    
    showLoading({ message: '加载中...' })
    hideLoading()
    
    expect(isLoading.value).toBe(false)
  })

  it('should handle successful async operation', async () => {
    const { isLoading, withLoading } = useLoading()
    const mockFn = vi.fn().mockResolvedValue('success')
    
    const result = await withLoading(mockFn, { message: '加载中...' })
    
    expect(result).toBe('success')
    expect(mockFn).toHaveBeenCalled()
    expect(isLoading.value).toBe(false)
  })

  it('should handle failed async operation', async () => {
    const { isLoading, withLoading } = useLoading()
    const mockFn = vi.fn().mockRejectedValue(new Error('Test error'))
    
    await expect(withLoading(mockFn, { message: '处理中...' })).rejects.toThrow('Test error')
    
    expect(mockFn).toHaveBeenCalled()
    expect(isLoading.value).toBe(false)
  })
})
