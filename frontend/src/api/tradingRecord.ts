import request from './request'
import type { ApiResponse } from './auth'

export interface TradingRecord {
  id: number
  time: string
  symbol: string
  direction: string
  price: number
  volume: number
  profit: number
  status: string
}

export interface TradingStatistics {
  totalTrades: number
  winRate: number
  avgProfit: number
  totalProfit: number
}

export interface TradingRecordResponse {
  records: TradingRecord[]
  total: number
  page: number
  limit: number
}

export function getTradingRecords(
  timeRange: string = 'all',
  symbol?: string,
  page: number = 1,
  limit: number = 20
) {
  return request.get<ApiResponse<TradingRecordResponse>>('/api/trading-record', {
    params: {
      time_range: timeRange,
      symbol,
      page,
      limit
    }
  })
}

export function getTradingStatistics(timeRange: string = 'all', symbol?: string) {
  return request.get<ApiResponse<TradingStatistics>>('/api/trading-record/statistics', {
    params: {
      time_range: timeRange,
      symbol
    }
  })
}

export function exportTradingRecords(timeRange: string = 'all', symbol?: string) {
  return request.get('/api/trading-record/export', {
    params: {
      time_range: timeRange,
      symbol
    },
    responseType: 'blob'
  })
}

export function getTradingSymbols() {
  return request.get<ApiResponse<Array<{value: string, label: string}>>>('/api/trading-record/symbols')
}

export function cancelOrder(orderId: string) {
  return request.post<ApiResponse<unknown>>(`/api/orders/${orderId}/cancel`)
}
