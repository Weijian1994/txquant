import { config } from '@vue/test-utils'
import { vi } from 'vitest'

config.global.provide = {
  ...(config.global.provide || {}),
  modal: { show: vi.fn(), hide: vi.fn() },
}

config.global.config = {
  ...(config.global.config || {}),
  compilerOptions: {
    ...((config.global.config as any)?.compilerOptions || {}),
    isCustomElement: (tag: string) => tag.startsWith('van-'),
  },
}

config.global.stubs = {
  ...(config.global.stubs || {}),
  'van-popup': { template: '<div><slot /></div>' },
}

