import request from './request'
import type { ApiResponse } from './auth'

export function getAccountSummary() {
  return request.get<ApiResponse<{ total_asset: number; today_pnl: number }>>('/api/account/summary')
}

export function getDashboardData() {
  return request.get<ApiResponse<{
    summary: any;
    future: any;
    stock: any;
    strategies: any;
    positions: any[];
  }>>('/api/dashboard')
}

export function getAccountFuture() {
  return request.get<ApiResponse<{ account_id: string; ctp_app_id?: string; ctp_auth_code?: string; mode: string }>>('/api/account/future')
}

export function putAccountFuture(data: { account_id: string; password: string; ctp_app_id?: string; ctp_auth_code?: string; mode: string; login_pwd: string }) {
  return request.put<ApiResponse<unknown>>('/api/account/future', data)
}

export function testAccountFuture(account_id: string, password: string, mode: string, ctp_app_id?: string, ctp_auth_code?: string) {
  return request.post<ApiResponse<{ connected: boolean }>>('/api/account/future/test', { account_id, password, mode, ctp_app_id, ctp_auth_code })
}

export function getAccountStock() {
  return request.get<ApiResponse<{ account_id: string; broker_id?: string; mode: string }>>('/api/account/stock')
}

export function putAccountStock(data: { account_id: string; password: string; broker_id?: string; mode: string; login_pwd: string }) {
  return request.put<ApiResponse<unknown>>('/api/account/stock', data)
}

export function testAccountStock(account_id: string, password: string, broker_id: string) {
  return request.post<ApiResponse<{ connected: boolean }>>('/api/account/stock/test', { account_id, password, broker_id })
}

export function getComplianceFuture() {
  return request.get<ApiResponse<Record<string, unknown>>>('/api/compliance/future')
}

export function postComplianceReport(data: Record<string, unknown>) {
  return request.post<ApiResponse<unknown>>('/api/compliance/future/report', data)
}

export function postComplianceAgreement() {
  return request.post<ApiResponse<unknown>>('/api/compliance/future/agreement')
}

export function postComplianceTestRecord(file: File) {
  const form = new FormData()
  form.append('file', file)
  return request.post<ApiResponse<unknown>>('/api/compliance/future/test-record', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export function postComplianceConfirmation(file: File) {
  const form = new FormData()
  form.append('file', file)
  return request.post<ApiResponse<unknown>>('/api/compliance/future/confirmation', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export function getComplianceStock() {
  return request.get<ApiResponse<Record<string, unknown>>>('/api/compliance/stock')
}

export function postComplianceStockReport(data: Record<string, unknown>) {
  return request.post<ApiResponse<unknown>>('/api/compliance/stock/report', data)
}

export function postComplianceStockAgreement() {
  return request.post<ApiResponse<unknown>>('/api/compliance/stock/agreement')
}

export function postComplianceStockTestRecord(file: File) {
  const form = new FormData()
  form.append('file', file)
  return request.post<ApiResponse<unknown>>('/api/compliance/stock/test-record', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export function postComplianceStockConfirmation(file: File) {
  const form = new FormData()
  form.append('file', file)
  return request.post<ApiResponse<unknown>>('/api/compliance/stock/confirmation', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export function postBacktest(params: { symbols: string[]; start_date: string; end_date: string; initial_capital: number; password: string }) {
  return request.post<ApiResponse<{ task_id: number }>>('/api/backtest', params)
}

export interface BacktestResultData {
  status: string
  result_file?: string
  stats?: Record<string, unknown>
  download_url?: string | null
}

export function getBacktestResult(taskId: number) {
  return request.get<ApiResponse<BacktestResultData>>(`/api/backtest/${taskId}`)
}

// 推送通知相关 API
export function getVapidPublicKey() {
  return request.get<ApiResponse<{ publicKey: string }>>('/api/push/vapid-public-key')
}

export function subscribePush(subscription: PushSubscription) {
  return request.post<ApiResponse<unknown>>('/api/push/subscribe', { subscription })
}

export function unsubscribePush() {
  return request.post<ApiResponse<unknown>>('/api/push/unsubscribe')
}

export function getPushStatus() {
  return request.get<ApiResponse<{ isSubscribed: boolean }>>('/api/push/status')
}

/** 带鉴权下载回测 CSV（使用 download_url，axios 带 token 请求 blob 后触发下载） */
export async function downloadBacktestCsv(taskId: number): Promise<void> {
  const r = await request.get<Blob>(`/api/backtest/${taskId}/download`, { responseType: 'blob' })
  const url = URL.createObjectURL(r.data)
  const a = document.createElement('a')
  a.href = url
  a.download = `backtest_${taskId}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

export function getMe() {
  return request.get<ApiResponse<{ username: string; avatar: string | null }>>('/api/user/me')
}

export function postAvatar(file: File) {
  const form = new FormData()
  form.append('file', file)
  return request.post<ApiResponse<{ avatar: string }>>('/api/user/avatar', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
}

export function putUsername(username: string, password: string) {
  return request.put<ApiResponse<unknown>>('/api/user/username', { username, password })
}

export function putAuthPassword(old_pwd: string, new_pwd: string) {
  return request.put<ApiResponse<unknown>>('/api/auth/password', { old_pwd, new_pwd })
}

export function getPositions() {
  return request.get<ApiResponse<Array<{ symbol?: string; direction?: string; volume?: number; [k: string]: unknown }>>>('/api/positions')
}

export function closePositions(symbols: string[], password: string, volume?: number, direction?: string) {
  return request.post<ApiResponse<unknown>>('/api/positions/close', { symbols, password, volume, direction })
}
