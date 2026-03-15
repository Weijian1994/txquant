import { describe, it, expect, beforeEach, vi } from 'vitest'
import { setActivePinia, createPinia } from 'pinia'
import { useUserStore } from './user'
import * as authApi from '../api/auth'

vi.mock('../api/auth', () => ({
  login: vi.fn(),
}))

describe('useUserStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    vi.mocked(authApi.login).mockReset()
  })

  it('setToken writes to localStorage', () => {
    const store = useUserStore()
    store.setToken('abc123')
    expect(localStorage.getItem('token')).toBe('abc123')
    expect(store.token).toBe('abc123')
  })

  it('setToken null removes from localStorage', () => {
    const store = useUserStore()
    store.setToken('x')
    store.setToken(null)
    expect(localStorage.getItem('token')).toBeNull()
    expect(store.token).toBeNull()
  })

  it('login success sets token and returns true', async () => {
    vi.mocked(authApi.login).mockResolvedValue({
      data: { code: 0, msg: 'success', data: { token: 'jwt-xyz' } },
    } as any)
    const store = useUserStore()
    const result = await store.login('alex', '123456')
    expect(result).toBe(true)
    expect(store.token).toBe('jwt-xyz')
    expect(localStorage.getItem('token')).toBe('jwt-xyz')
    expect(authApi.login).toHaveBeenCalledWith({ username: 'alex', password: '123456' })
  })

  it('login fail throws', async () => {
    vi.mocked(authApi.login).mockResolvedValue({
      data: { code: 1003, msg: '用户名或密码错误', data: null },
    } as any)
    const store = useUserStore()
    await expect(store.login('alex', 'wrong')).rejects.toThrow()
    expect(store.token).toBeNull()
  })

  it('login no token throws', async () => {
    vi.mocked(authApi.login).mockResolvedValue({
      data: { code: 0, msg: 'success', data: {} },
    } as any)
    const store = useUserStore()
    await expect(store.login('alex', '123456')).rejects.toThrow('未返回 token')
  })

  it('logout clears token', () => {
    const store = useUserStore()
    store.setToken('x')
    store.logout()
    expect(store.token).toBeNull()
    expect(localStorage.getItem('token')).toBeNull()
  })

  it('isLoggedIn returns true when token exists', () => {
    const store = useUserStore()
    store.setToken('x')
    expect(store.isLoggedIn()).toBe(true)
    store.setToken(null)
    expect(store.isLoggedIn()).toBe(false)
  })
})
