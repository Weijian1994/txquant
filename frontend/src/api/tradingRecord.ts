import request from './request'
import type { ApiResponse } from './auth'

export interface TradingRecord {
  id: number
  order_id: string
  time: string
  symbol: string
  direction: string
  price: number
  volume: number
  profit: number
  fee: number
  status: string
  is_expired: boolean
}

export interface TradingStatistics {
  totalTrades: number
  winRate: number
  avgProfit: number
  totalProfit: number
  totalFee?: number
  avgFee?: number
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

export function getTradingStatistics(timeRange: string = 'all') {
  return request.get<ApiResponse<TradingStatistics>>('/api/trading-record/statistics', {
    params: {
      time_range: timeRange
    }
  })
}

export function exportTradingRecords(timeRange: string = 'all') {
  return request.get('/api/trading-record/export', {
    params: {
      time_range: timeRange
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

export interface Trade {
  trade_id: string
  symbol: string
  direction: string
  offset: string
  price: number
  volume: number
  trade_time: string
  fee: number
  order_id: string
}

export interface TradeResponse {
  trades: Trade[]
  total: number
}

export interface Order {
  order_id: string
  symbol: string
  direction: string
  offset: string
  limit_price: number
  volume_orign: number
  volume_left: number
  status: string
  insert_time: string
  exchange_order_id: string
}

export interface OrderResponse {
  orders: Order[]
  total: number
}

export function getTrades(startTime?: string, endTime?: string) {
  return request.get<ApiResponse<TradeResponse>>('/api/trades', {
    params: {
      start_time: startTime,
      end_time: endTime
    }
  })
}

export function getOrders(startTime?: string, endTime?: string, status?: string) {
  return request.get<ApiResponse<OrderResponse>>('/api/orders_v2', {
    params: {
      start_time: startTime,
      end_time: endTime,
      status
    }
  })
}
