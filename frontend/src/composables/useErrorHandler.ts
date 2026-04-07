import { ref } from 'vue'
import { showToast } from 'vant'
import type { ApiError } from '../types'

/**
 * 通用错误处理函数
 * @param err 错误对象
 * @param defaultMessage 默认错误消息
 * @returns 格式化后的错误消息
 */
export function handleError(err: ApiError, defaultMessage: string = '操作失败，请稍后重试'): string {
  let errorMessage = defaultMessage
  
  // 处理网络错误
  if (err.response) {
    // 服务器返回错误
    let data = err.response.data
    const status = err.response.status
    
    // 检查data是否为字符串，如果是，尝试解析为JSON
    if (typeof data === 'string') {
      try {
        data = JSON.parse(data)
      } catch (e) {
        // 如果不是有效的JSON，直接使用字符串作为错误消息
        errorMessage = data
        showToast({
          message: errorMessage,
          type: 'fail',
          duration: 3000
        })
        return errorMessage
      }
    }
    
    // 获取错误码和错误消息
    const code = data?.code ?? data?.detail?.code
    const msg = data?.msg ?? data?.detail?.msg
    
    if (data) {
      // 处理特定错误码
      if (code === 1003) {
        errorMessage = '密码错误'
      } else if (status === 429 && (code === 9000 || data?.detail?.code === 9000)) {
        errorMessage = msg || '登录失败次数过多，请15分钟后再试'
      } else if (msg) {
        errorMessage = msg
      } else if (data.detail?.msg) {
        errorMessage = data.detail.msg
      } else if (data.error) {
        errorMessage = data.error
      }
    } else if (status) {
      // 根据HTTP状态码处理
      switch (status) {
        case 400:
          errorMessage = '请求参数错误'
          break
        case 401:
          errorMessage = '未授权，请重新登录'
          break
        case 403:
          errorMessage = '权限不足'
          break
        case 404:
          errorMessage = '请求的资源不存在'
          break
        case 429:
          errorMessage = '请求过于频繁，请稍后再试'
          break
        case 500:
          errorMessage = '服务器内部错误'
          break
        default:
          errorMessage = `请求失败 (${status})`
      }
    }
  } else if (err.message) {
    // 客户端错误
    if (err.message.includes('Network Error')) {
      errorMessage = '网络连接失败，请检查网络设置'
    } else if (err.message.includes('timeout')) {
      errorMessage = '请求超时，请稍后再试'
    } else {
      errorMessage = err.message
    }
  }
  
  // 显示错误提示
  showToast({
    message: errorMessage,
    type: 'fail',
    duration: 3000
  })
  
  return errorMessage
}

/**
 * 错误处理组合式函数
 * 提供统一的错误处理机制
 */
export function useErrorHandler() {
  // 错误状态
  const error = ref('')
  const isError = ref(false)
  
  /**
   * 处理错误
   * @param err 错误对象
   * @param defaultMessage 默认错误消息
   * @returns 格式化后的错误消息
   */
  function handleErrorWithState(err: ApiError, defaultMessage: string = '操作失败，请稍后重试'): string {
    const errorMessage = handleError(err, defaultMessage)
    
    // 更新错误状态
    error.value = errorMessage
    isError.value = true
    
    return errorMessage
  }
  
  /**
   * 清除错误
   */
  function clearError() {
    error.value = ''
    isError.value = false
  }
  
  /**
   * 处理异步操作并自动管理错误
   * @param asyncFn 异步函数
   * @param options 配置选项
   * @returns 异步操作的结果
   */
  async function withErrorHandling<T>(
    asyncFn: () => Promise<T>,
    options?: {
      successMessage?: string
      errorMessage?: string
    }
  ): Promise<T | null> {
    try {
      const result = await asyncFn()
      
      // 显示成功提示
      if (options?.successMessage) {
        showToast({
          message: options.successMessage,
          type: 'success',
          duration: 2000
        })
      }
      
      return result
    } catch (err) {
      handleErrorWithState(err as ApiError, options?.errorMessage)
      return null
    }
  }
  
  return {
    error,
    isError,
    handleError: handleErrorWithState,
    clearError,
    withErrorHandling
  }
}
