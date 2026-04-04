import { ref } from 'vue'
import { showToast } from 'vant'

/**
 * 加载状态管理组合式函数
 * 提供统一的加载状态控制
 */
export function useLoading() {
  // 加载状态
  const isLoading = ref(false)
  let toastInstance: any = null
  
  /**
   * 显示加载提示
   * @param options 加载提示配置
   */
  function showLoading(options: {
    message?: string
    forbidClick?: boolean
    type?: 'toast' | 'fullscreen'
  } = {}) {
    const {
      message = '加载中...',
      forbidClick = true,
      type = 'toast'
    } = options
    
    isLoading.value = true
    
    if (type === 'toast') {
      toastInstance = showToast({
        message,
        forbidClick,
        duration: 0
      })
    }
    // fullscreen 类型不需要显示 toast，因为页面会显示加载覆盖层
  }
  
  /**
   * 隐藏加载提示
   */
  function hideLoading() {
    isLoading.value = false
    if (toastInstance && typeof toastInstance.close === 'function') {
      toastInstance.close()
    }
  }
  
  /**
   * 执行异步操作并自动管理加载状态
   * @param asyncFn 异步函数
   * @param options 加载提示配置
   * @returns 异步操作的结果
   */
  async function withLoading<T>(
    asyncFn: () => Promise<T>,
    options?: {
      message?: string
      forbidClick?: boolean
      type?: 'toast' | 'fullscreen'
    }
  ): Promise<T> {
    try {
      showLoading(options)
      return await asyncFn()
    } finally {
      hideLoading()
    }
  }
  
  return {
    isLoading,
    showLoading,
    hideLoading,
    withLoading
  }
}
