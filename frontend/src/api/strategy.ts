import request from './request'
import type { ApiResponse } from './auth'

export interface SymbolRiskConfig {
  max_position?: number
  stop_loss?: number // 百分比
  take_profit?: number // 百分比
  max_trades_per_day?: number
}

export interface SymbolConfig {
  code: string
  market: string
  liquidity: number
  trend: number
  volatility: number
  enabled: boolean
  mode: string // 'sim' or 'real'
  risk?: SymbolRiskConfig
}

export interface RiskConfig {
  max_position_stock: number
  max_position_future: number
  daily_loss_limit: number
}

export interface StrategyConfigData {
  symbols: SymbolConfig[]
  risk: RiskConfig
  status?: string
}

export function getStrategies() {
  return request.get<ApiResponse<StrategyConfigData>>('/api/strategies')
}

export function putStrategies(config: StrategyConfigData, password: string) {
  return request.put<ApiResponse<unknown>>('/api/strategies', { config, password })
}

export function startAllStrategies(password: string) {
  return request.post<ApiResponse<unknown>>('/api/strategies/start-all', { password })
}

export function pauseAllStrategies(password: string) {
  return request.post<ApiResponse<unknown>>('/api/strategies/pause-all', { password })
}
