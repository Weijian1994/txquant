import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { StrategyConfigData, SymbolConfig } from '../api/strategy'
import { getStrategies } from '../api/strategy'

const defaultConfig: StrategyConfigData = {
  symbols: [],
  risk: { max_position_per_symbol: 10, daily_loss_limit: 5000 },
}

export const useStrategyStore = defineStore('strategy', () => {
  const config = ref<StrategyConfigData>({ ...defaultConfig })

  async function fetchConfig() {
    const { data } = await getStrategies()
    if (data.code === 0 && data.data) {
      config.value = {
        symbols: data.data.symbols || [],
        risk: data.data.risk || defaultConfig.risk,
        status: data.data.status,
      }
    }
    return config.value
  }

  function setConfig(c: Partial<StrategyConfigData>) {
    if (c.symbols !== undefined) config.value.symbols = c.symbols
    if (c.risk !== undefined) config.value.risk = c.risk
  }

  function addSymbol(s: SymbolConfig) {
    config.value.symbols = [...config.value.symbols, s]
  }

  function removeSymbol(index: number) {
    config.value.symbols = config.value.symbols.filter((_, i) => i !== index)
  }

  function updateSymbol(index: number, patch: Partial<SymbolConfig>) {
    const list = [...config.value.symbols]
    list[index] = { ...list[index], ...patch }
    config.value.symbols = list
  }

  return { config, fetchConfig, setConfig, addSymbol, removeSymbol, updateSymbol }
})
