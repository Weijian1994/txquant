import { describe, it, expect, vi, beforeEach } from 'vitest'
import { useErrorHandler, handleError } from './useErrorHandler'
import { showToast } from 'vant'

vi.mock('vant', () => ({
  showToast: vi.fn(),
}))

describe('useErrorHandler', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  describe('handleError function', () => {
    it('should return default message for unknown error', () => {
      const error = {}
      const result = handleError(error)
      expect(result).toBe('操作失败，请稍后重试')
      expect(showToast).toHaveBeenCalledWith({
        message: '操作失败，请稍后重试',
        type: 'fail',
        duration: 3000
      })
    })

    it('should handle network error', () => {
      const error = { message: 'Network Error' }
      const result = handleError(error)
      expect(result).toBe('网络连接失败，请检查网络设置')
      expect(showToast).toHaveBeenCalledWith({
        message: '网络连接失败，请检查网络设置',
        type: 'fail',
        duration: 3000
      })
    })

    it('should handle timeout error', () => {
      const error = { message: 'timeout' }
      const result = handleError(error)
      expect(result).toBe('请求超时，请稍后再试')
      expect(showToast).toHaveBeenCalledWith({
        message: '请求超时，请稍后再试',
        type: 'fail',
        duration: 3000
      })
    })

    it('should handle server error with msg', () => {
      const error = {
        response: {
          data: { msg: '服务器错误' }
        }
      }
      const result = handleError(error)
      expect(result).toBe('服务器错误')
      expect(showToast).toHaveBeenCalledWith({
        message: '服务器错误',
        type: 'fail',
        duration: 3000
      })
    })

    it('should handle HTTP status code error', () => {
      const error = {
        response: {
          status: 404
        }
      }
      const result = handleError(error)
      expect(result).toBe('请求的资源不存在')
      expect(showToast).toHaveBeenCalledWith({
        message: '请求的资源不存在',
        type: 'fail',
        duration: 3000
      })
    })
  })

  describe('useErrorHandler composable', () => {
    it('should return error state and methods', () => {
      const { error, isError, handleError: handleErrorWithState, clearError, withErrorHandling } = useErrorHandler()
      
      expect(error.value).toBe('')
      expect(isError.value).toBe(false)
      expect(typeof handleErrorWithState).toBe('function')
      expect(typeof clearError).toBe('function')
      expect(typeof withErrorHandling).toBe('function')
    })

    it('should update error state when handleError is called', () => {
      const { error, isError, handleError: handleErrorWithState } = useErrorHandler()
      const testError = { message: 'Test error' }
      
      handleErrorWithState(testError)
      
      expect(error.value).toBe('Test error')
      expect(isError.value).toBe(true)
    })

    it('should clear error state when clearError is called', () => {
      const { error, isError, handleError: handleErrorWithState, clearError } = useErrorHandler()
      const testError = { message: 'Test error' }
      
      handleErrorWithState(testError)
      clearError()
      
      expect(error.value).toBe('')
      expect(isError.value).toBe(false)
    })

    it('should handle successful async operation', async () => {
      const { withErrorHandling } = useErrorHandler()
      const mockFn = vi.fn().mockResolvedValue('success')
      
      const result = await withErrorHandling(mockFn, { successMessage: '操作成功' })
      
      expect(result).toBe('success')
      expect(mockFn).toHaveBeenCalled()
      expect(showToast).toHaveBeenCalledWith({
        message: '操作成功',
        type: 'success',
        duration: 2000
      })
    })

    it('should handle failed async operation', async () => {
      const { withErrorHandling } = useErrorHandler()
      const mockFn = vi.fn().mockRejectedValue({ message: 'Test error' })
      
      const result = await withErrorHandling(mockFn, { errorMessage: '操作失败' })
      
      expect(result).toBe(null)
      expect(mockFn).toHaveBeenCalled()
      expect(showToast).toHaveBeenCalledWith({
        message: 'Test error',
        type: 'fail',
        duration: 3000
      })
    })
  })
})
