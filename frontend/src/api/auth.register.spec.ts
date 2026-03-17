import { describe, it, expect, beforeEach, vi } from 'vitest'
import axios from 'axios'
import { register } from './auth'

vi.mock('axios', () => ({
  default: {
    post: vi.fn(),
    create: () => ({ post: vi.fn(), interceptors: { request: { use: () => {} }, response: { use: () => {} } } }),
  },
}))

describe('auth api - register', () => {
  beforeEach(() => {
    vi.mocked(axios.post).mockReset()
  })

  it('register calls POST /api/auth/register with credentials', async () => {
    vi.mocked(axios.post).mockResolvedValue({
      data: { code: 0, msg: 'success', data: { token: 'jwt' } },
    })
    await register({ username: 'newuser', password: '123456' })
    expect(axios.post).toHaveBeenCalledWith(
      'http://localhost:8000/api/auth/register',
      { username: 'newuser', password: '123456' },
      expect.objectContaining({
        timeout: 10000,
        headers: { 'Content-Type': 'application/json' },
      })
    )
  })

  it('register returns error when username already exists', async () => {
    vi.mocked(axios.post).mockResolvedValue({
      data: { code: 1001, msg: 'username already exists' },
    })
    const result = await register({ username: 'existinguser', password: '123456' })
    expect(result.code).toBe(1001)
    expect(result.msg).toBe('username already exists')
  })

  it('register returns error when password is too short', async () => {
    vi.mocked(axios.post).mockResolvedValue({
      data: { code: 1002, msg: 'password too short' },
    })
    const result = await register({ username: 'newuser', password: '123' })
    expect(result.code).toBe(1002)
    expect(result.msg).toBe('password too short')
  })
})
