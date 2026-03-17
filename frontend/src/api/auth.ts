import axios from 'axios'
import request from './request'

export interface LoginReq {
  username: string
  password: string
}

export interface ApiResponse<T = unknown> {
  code: number
  msg: string
  data: T
}

/** 登录直连后端，绕过代理，避免中间层返回 429 */
const loginBaseURL = import.meta.env.VITE_LOGIN_DIRECT_URL || ''

export function login(data: LoginReq) {
  if (loginBaseURL) {
    return axios.post<ApiResponse<{ token: string }>>(`${loginBaseURL}/api/auth/login`, data, {
      timeout: 10000,
      headers: { 'Content-Type': 'application/json' },
    })
  }
  return request.post<ApiResponse<{ token: string }>>('/api/auth/login', data)
}

export function register(data: LoginReq) {
  if (loginBaseURL) {
    return axios.post<ApiResponse<{ token: string }>>(`${loginBaseURL}/api/auth/register`, data, {
      timeout: 10000,
      headers: { 'Content-Type': 'application/json' },
    })
  }
  return request.post<ApiResponse<{ token: string }>>('/api/auth/register', data)
}
