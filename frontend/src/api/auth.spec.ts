import { describe, it, expect, beforeEach, vi } from 'vitest'
import axios from 'axios'
import { login } from './auth'

vi.mock('axios', () => ({
  default: {
    post: vi.fn(),
    create: () => ({ post: vi.fn(), interceptors: { request: { use: () => {} }, response: { use: () => {} } } }),
  },
}))

describe('auth api', () => {
  beforeEach(() => {
    vi.mocked(axios.post).mockReset()
  })

  it('login calls POST /api/auth/login with credentials', async () => {
    vi.mocked(axios.post).mockResolvedValue({
      data: { code: 0, msg: 'success', data: { token: 'jwt' } },
    })
    await login({ username: 'alex', password: '123456' })
    expect(axios.post).toHaveBeenCalledWith(
      'http://localhost:8000/api/auth/login',
      { username: 'alex', password: '123456' },
      expect.objectContaining({
        timeout: 10000,
        headers: { 'Content-Type': 'application/json' },
      })
    )
  })
})
