import axios from 'axios'
import router from '../router'
import { handleError, ApiError } from '../composables/useErrorHandler'

const TOKEN_KEY = 'token'

const request = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '',
  timeout: 10000,
})

// 重试配置
const MAX_RETRIES = 3
const RETRY_DELAY = 1000

request.interceptors.request.use((config) => {
  // 检查配置是否存在
  if (!config) {
    return config
  }
  
  // 添加token
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers = config.headers || {}
    config.headers.Authorization = `Bearer ${token}`
  }
  
  // 确保Content-Type设置
  if (config.method?.toLowerCase() === 'post' || config.method?.toLowerCase() === 'put') {
    if (!config.headers['Content-Type'] && !config.headers['content-type']) {
      config.headers['Content-Type'] = 'application/json'
    }
  }
  
  return config
})

function getApiCode(data: any): number | undefined {
  return data?.code ?? data?.detail?.code
}
function getApiMsg(data: any): string | undefined {
  return data?.msg ?? data?.detail?.msg
}

request.interceptors.response.use(
  (res) => res,
  (err: ApiError) => {
    const status = err.response?.status
    
    // 优先处理 401 错误 - 必须在重试逻辑之前处理
    if (status === 401) {
      localStorage.removeItem(TOKEN_KEY)
      handleError(err, '登录已过期，请重新登录')
      router.replace('/login')
      return Promise.reject(err)
    }
    
    // 处理网络错误和超时重试
    const config = err.config
    if (config) {
      if (!config.__retryCount) {
        config.__retryCount = 0
      }
      
      // 只对网络错误和超时错误进行重试
      if (config.__retryCount < MAX_RETRIES && !err.response && 
          (err.code === 'ECONNABORTED' || err.code === 'ERR_NETWORK')) {
        config.__retryCount += 1
        return new Promise((resolve) => {
          setTimeout(() => {
            console.log(`请求重试 ${config.__retryCount}/${MAX_RETRIES}`)
            resolve(axios(config))
          }, RETRY_DELAY * config.__retryCount)
        })
      }
    }
    
    // 使用统一的错误处理函数
    handleError(err)
    
    return Promise.reject(err)
  }
)

export default request
