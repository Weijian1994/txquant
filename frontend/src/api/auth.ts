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

export function login(data: LoginReq) {
  return request.post<ApiResponse<{ token: string }>>('/api/auth/login', data)
}

export function register(data: LoginReq) {
  return request.post<ApiResponse<{ token: string }>>('/api/auth/register', data)
}
