import axios from 'axios'
import { showToast } from 'vant'
import router from '../router'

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

// 重试函数
function retryRequest(config: any, error: any, retryCount = 0) {
  // 检查是否已经达到最大重试次数
  if (retryCount >= MAX_RETRIES) {
    return Promise.reject(error)
  }
  
  // 只对网络错误和超时错误进行重试
  if (!error.response && (error.code === 'ECONNABORTED' || error.code === 'ERR_NETWORK')) {
    // 延迟重试
    return new Promise((resolve) => {
      setTimeout(() => {
        console.log(`请求重试 ${retryCount + 1}/${MAX_RETRIES}`)
        // 重新发送请求
        resolve(axios(config))
      }, RETRY_DELAY * (retryCount + 1)) // 指数退避
    })
  }
  
  return Promise.reject(error)
}

request.interceptors.response.use(
  (res) => res,
  (err) => {
    const config = err.config
    
    // 检查是否可以重试
    if (config && !config.__retryCount) {
      config.__retryCount = 0
    }
    
    if (config && config.__retryCount < MAX_RETRIES) {
      config.__retryCount += 1
      return retryRequest(config, err, config.__retryCount - 1)
    }
    
    // 处理网络错误
    if (!err.response) {
      if (err.code === 'ECONNABORTED') {
        showToast('请求超时，请稍后重试')
      } else if (err.code === 'ERR_NETWORK') {
        showToast('网络错误，请检查网络连接')
      } else {
        showToast('请求失败，请稍后重试')
      }
      return Promise.reject(err)
    }
    
    const data = err.response?.data
    const code = getApiCode(data)
    const msg = getApiMsg(data)
    const status = err.response?.status
    
    // 处理401错误
    if (status === 401) {
      // 直接清除localStorage中的token，避免使用useUserStore
      localStorage.removeItem(TOKEN_KEY)
      router.replace('/login')
    }
    
    // 处理403错误
    if (status === 403) {
      showToast('权限不足')
    }
    
    // 处理404错误
    if (status === 404) {
      showToast('请求的资源不存在')
    }
    
    // 处理500错误
    if (status === 500) {
      showToast('服务器内部错误')
    }
    
    // 处理特定错误码
    if (code === 1003) {
      showToast('密码错误')
    }
    
    // 处理请求频率限制
    if (status === 429 && (code === 9000 || data?.detail?.code === 9000)) {
      showToast(msg || '登录失败次数过多，请15分钟后再试')
    }
    
    // 处理其他错误
    if (msg) {
      showToast(msg)
    }
    
    return Promise.reject(err)
  }
)

export default request
