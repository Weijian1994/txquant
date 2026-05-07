import { defineStore } from 'pinia'
import { ref } from 'vue'
import { login as apiLogin } from '../api/auth'

const TOKEN_KEY = 'token'

function decodeJwtToken(token: string): { exp?: number } | null {
  try {
    const parts = token.split('.')
    if (parts.length !== 3) return null
    
    const payload = parts[1]
    const decoded = atob(payload.replace(/-/g, '+').replace(/_/g, '/'))
    return JSON.parse(decoded)
  } catch {
    return null
  }
}

function isTokenExpired(token: string): boolean {
  const payload = decodeJwtToken(token)
  if (!payload || typeof payload.exp !== 'number') return true
  
  const currentTime = Date.now() / 1000
  return payload.exp < currentTime
}

export const useUserStore = defineStore('user', () => {
  const token = ref<string | null>(localStorage.getItem(TOKEN_KEY))
  let loginPromise: Promise<boolean> | null = null

  function setToken(t: string | null) {
    token.value = t
    if (t) localStorage.setItem(TOKEN_KEY, t)
    else localStorage.removeItem(TOKEN_KEY)
  }

  async function login(username: string, password: string) {
    if (loginPromise) return loginPromise
    loginPromise = (async () => {
      try {
        const { data } = await apiLogin({ username, password })
        if (data.code !== 0) {
          throw new Error(data.msg || '登录失败')
        }
        const t = data.data?.token
        if (t) {
          setToken(t)
          return true
        }
        throw new Error('未返回 token')
      } finally {
        loginPromise = null
      }
    })()
    return loginPromise
  }

  function logout() {
    setToken(null)
  }

  function isTokenValid(): boolean {
    if (!token.value) return false
    return !isTokenExpired(token.value)
  }

  const isLoggedIn = () => {
    if (!token.value) return false
    return !isTokenExpired(token.value)
  }

  return { token, setToken, login, logout, isLoggedIn, isTokenValid }
})
