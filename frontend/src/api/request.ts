import axios from 'axios'
import { showToast } from 'vant'

const request = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || '',
  timeout: 10000,
})

request.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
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
  (err) => {
    const data = err.response?.data
    const code = getApiCode(data)
    const msg = getApiMsg(data)
    if (err.response?.status === 401 || code === 1002) {
      localStorage.removeItem('token')
      window.location.href = '/login'
    }
    if (code === 1003) {
      showToast('密码错误')
    }
    if (err.response?.status === 429 && (code === 9000 || data?.detail?.code === 9000)) {
      showToast(msg || '登录失败次数过多，请15分钟后再试')
    }
    return Promise.reject(err)
  }
)

export default request
