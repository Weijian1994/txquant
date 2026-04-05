// 全局类型定义

// API 错误类型
export interface ApiError {
  response?: {
    data?: {
      msg?: string;
      detail?: { msg?: string };
      error?: string;
    };
    status?: number;
  };
  message?: string;
}

// 用户信息类型
export interface UserInfo {
  id: number;
  username: string;
  email: string;
  avatar?: string;
  createdAt: string;
  updatedAt: string;
}

// 交易策略类型
export interface TradingStrategy {
  id: number;
  name: string;
  description: string;
  parameters: Record<string, any>;
  status: 'active' | 'inactive';
  createdAt: string;
  updatedAt: string;
}

// 回测结果类型
export interface BacktestResult {
  id: number;
  strategyId: number;
  startTime: string;
  endTime: string;
  totalTrades: number;
  winRate: number;
  profit: number;
  maxDrawdown: number;
  sharpeRatio: number;
  createdAt: string;
}

// 交易记录类型
export interface TradingRecord {
  id: number;
  strategyId: number;
  symbol: string;
  direction: 'buy' | 'sell';
  price: number;
  quantity: number;
  timestamp: string;
  status: 'pending' | 'executed' | 'cancelled';
}

// 通知设置类型
export interface NotificationSettings {
  email: boolean;
  sms: boolean;
  push: boolean;
  tradeAlerts: boolean;
  systemAlerts: boolean;
}

// 账户绑定类型
export interface AccountBinding {
  id: number;
  platform: string;
  accountId: string;
  status: 'active' | 'inactive';
  createdAt: string;
  updatedAt: string;
}

// 路由元信息类型
export interface RouteMeta {
  requiresAuth: boolean;
  title?: string;
  permissions?: string[];
}

// 性能监控数据类型
export interface PerformanceData {
  pageLoad: {
    startTime: number;
    endTime: number;
    duration: number;
  };
  networkRequests: Array<{
    url: string;
    method: string;
    startTime: number;
    endTime: number;
    duration: number;
    status: number;
    size: number;
  }>;
  renderTime: number;
  memoryUsage: number;
}

// 全局配置类型
export interface AppConfig {
  apiBaseUrl: string;
  wsBaseUrl: string;
  appVersion: string;
  environment: 'development' | 'production';
}
