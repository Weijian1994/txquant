# 天行量化系统 API 文档

## 1. 概述

本文档描述了天行量化系统的API接口，包括认证、用户管理、账户管理、策略管理、回测管理等功能。

### 基础信息
- **API 基础路径**：`/api`
- **认证方式**：JWT Bearer Token
- **响应格式**：JSON
- **错误处理**：统一的错误响应格式

## 2. 认证接口

### 2.1 登录
- **接口**：`POST /api/auth/login`
- **描述**：用户登录
- **请求参数**：
  - `username`：用户名（必填）
  - `password`：密码（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
      "user": {
        "username": "alex",
        "avatar": null
      }
    }
  }
  ```

### 2.2 注销
- **接口**：`POST /api/auth/logout`
- **描述**：用户注销
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

## 3. 用户管理接口

### 3.1 获取用户信息
- **接口**：`GET /api/user/me`
- **描述**：获取当前用户信息
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "username": "alex",
      "avatar": null
    }
  }
  ```

### 3.2 更新用户名
- **接口**：`PUT /api/user/username`
- **描述**：更新用户名
- **认证**：需要JWT Token
- **请求参数**：
  - `username`：新用户名（必填）
  - `password`：当前密码（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

### 3.3 上传头像
- **接口**：`POST /api/user/avatar`
- **描述**：上传用户头像
- **认证**：需要JWT Token
- **请求参数**：
  - `file`：头像文件（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "avatar": "/uploads/avatar_1_image.png"
    }
  }
  ```

## 4. 账户管理接口

### 4.1 获取账户摘要
- **接口**：`GET /api/account/summary`
- **描述**：获取账户资产摘要
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "total_asset": 100000,
      "today_pnl": 500
    }
  }
  ```

### 4.2 获取期货账户
- **接口**：`GET /api/account/future`
- **描述**：获取期货账户信息
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "account_id": "123456",
      "ctp_app_id": "app_id",
      "ctp_auth_code": "auth_code",
      "mode": "sim"
    }
  }
  ```

### 4.3 更新期货账户
- **接口**：`PUT /api/account/future`
- **描述**：更新期货账户信息
- **认证**：需要JWT Token
- **请求参数**：
  - `account_id`：账户ID（必填）
  - `password`：账户密码（必填）
  - `ctp_app_id`：CTP App ID
  - `ctp_auth_code`：CTP Auth Code
  - `mode`：交易模式（sim或real）
  - `login_pwd`：系统登录密码（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

### 4.4 测试期货账户
- **接口**：`POST /api/account/future/test`
- **描述**：测试期货账户连接
- **请求参数**：
  - `account_id`：账户ID（必填）
  - `password`：账户密码（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "连接成功",
    "data": {
      "connected": true,
      "balance": 100000
    }
  }
  ```

### 4.5 获取股票账户
- **接口**：`GET /api/account/stock`
- **描述**：获取股票账户信息
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "account_id": "654321",
      "broker_id": "broker_id",
      "mode": "sim"
    }
  }
  ```

### 4.6 更新股票账户
- **接口**：`PUT /api/account/stock`
- **描述**：更新股票账户信息
- **认证**：需要JWT Token
- **请求参数**：
  - `account_id`：账户ID（必填）
  - `password`：账户密码（必填）
  - `broker_id`：券商ID
  - `mode`：交易模式（sim或real）
  - `login_pwd`：系统登录密码（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

### 4.7 测试股票账户
- **接口**：`POST /api/account/stock/test`
- **描述**：测试股票账户连接
- **请求参数**：
  - `account_id`：账户ID（必填）
  - `password`：账户密码（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "连接成功",
    "data": {
      "connected": true,
      "balance": 100000
    }
  }
  ```

## 5. 策略管理接口

### 5.1 获取策略配置
- **接口**：`GET /api/strategies`
- **描述**：获取策略配置
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "symbols": [
        {
          "code": "rb2505",
          "market": "future",
          "liquidity": 1.0,
          "trend": 1.0,
          "volatility": 1.0,
          "enabled": true
        }
      ],
      "risk": {
        "max_position_per_symbol": 10,
        "daily_loss_limit": 5000
      },
      "status": "paused"
    }
  }
  ```

### 5.2 更新策略配置
- **接口**：`PUT /api/strategies`
- **描述**：更新策略配置
- **认证**：需要JWT Token
- **请求参数**：
  - `config`：策略配置（必填）
    - `symbols`：品种配置列表
    - `risk`：风险配置
  - `password`：系统登录密码（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "symbols": [...],
      "risk": {...}
    }
  }
  ```

### 5.3 启动所有策略
- **接口**：`POST /api/strategies/start-all`
- **描述**：启动所有策略
- **认证**：需要JWT Token
- **请求参数**：
  - `password`：系统登录密码（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

### 5.4 暂停所有策略
- **接口**：`POST /api/strategies/pause-all`
- **描述**：暂停所有策略
- **认证**：需要JWT Token
- **请求参数**：
  - `password`：系统登录密码（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

## 6. 回测管理接口

### 6.1 创建回测任务
- **接口**：`POST /api/backtest`
- **描述**：创建回测任务
- **认证**：需要JWT Token
- **请求参数**：
  - `symbol`：品种代码（必填）
  - `start_date`：开始日期（必填）
  - `end_date`：结束日期（必填）
  - `strategy`：策略类型（必填）
  - `params`：策略参数
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "task_id": "1"
    }
  }
  ```

### 6.2 获取回测结果
- **接口**：`GET /api/backtest/{task_id}`
- **描述**：获取回测结果
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "task_id": "1",
      "status": "completed",
      "result": {
        "total_trades": 10,
        "win_rate": 0.6,
        "total_pnl": 1000,
        "max_drawdown": 0.1
      }
    }
  }
  ```

### 6.3 获取回测任务列表
- **接口**：`GET /api/backtest`
- **描述**：获取回测任务列表
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": [
      {
        "task_id": "1",
        "symbol": "rb2505",
        "status": "completed",
        "created_at": "2024-01-01 12:00:00"
      }
    ]
  }
  ```

## 7. 持仓管理接口

### 7.1 获取持仓列表
- **接口**：`GET /api/positions`
- **描述**：获取持仓列表
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": [
      {
        "symbol": "rb2505",
        "direction": "long",
        "volume": 2,
        "unrealized_pnl": 100,
        "mode": "sim"
      }
    ]
  }
  ```

### 7.2 平仓
- **接口**：`POST /api/positions/close`
- **描述**：平仓
- **认证**：需要JWT Token
- **请求参数**：
  - `symbols`：品种代码列表（必填）
  - `password`：系统登录密码（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

## 8. 订单管理接口

### 8.1 获取订单列表
- **接口**：`GET /api/orders`
- **描述**：获取订单列表
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": [
      {
        "order_id": "1",
        "symbol": "rb2505",
        "direction": "BUY",
        "price": 3500,
        "volume": 2,
        "status": "filled",
        "created_at": "2024-01-01 12:00:00"
      }
    ]
  }
  ```

## 9. 合规管理接口

### 9.1 获取合规协议
- **接口**：`GET /api/compliance/agreement`
- **描述**：获取合规协议
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "id": 1,
      "content": "合规协议内容...",
      "version": "1.0",
      "signed": true
    }
  }
  ```

### 9.2 签署合规协议
- **接口**：`POST /api/compliance/agreement/sign`
- **描述**：签署合规协议
- **认证**：需要JWT Token
- **请求参数**：
  - `agreement_id`：协议ID（必填）
  - `password`：系统登录密码（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

## 10. 监控接口

### 10.1 获取系统状态
- **接口**：`GET /api/monitor/status`
- **描述**：获取系统状态
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "cpu": {
        "percent": 50,
        "count": 4
      },
      "memory": {
        "percent": 60,
        "used_gb": 4.8,
        "total_gb": 8
      },
      "disk": {
        "percent": 30,
        "used_gb": 30,
        "total_gb": 100
      },
      "database": "ok",
      "uptime": {
        "seconds": 3600,
        "formatted": "1h 0m 0s"
      }
    }
  }
  ```

### 10.2 健康检查
- **接口**：`GET /api/monitor/health`
- **描述**：健康检查
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "ok",
    "data": {
      "status": "healthy"
    }
  }
  ```

## 11. WebSocket 接口

### 11.1 连接WebSocket
- **接口**：`ws://localhost:8000/ws`
- **描述**：WebSocket连接，用于实时数据推送
- **认证**：通过URL参数 `token` 传递JWT Token
- **消息类型**：
  - `account`：账户信息更新
  - `position`：持仓信息更新
  - `order`：订单信息更新
  - `market`：市场数据更新

## 12. 错误码

| 错误码 | 描述 |
|-------|------|
| 0 | 成功 |
| 1001 | 参数错误 |
| 1002 | 未找到资源 |
| 1003 | 密码错误 |
| 1004 | 未授权 |
| 1005 | 执行器不可用 |
| 1006 | 系统错误 |

## 13. 示例请求

### 13.1 使用 curl 登录
```bash
curl -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "alex", "password": "123456"}'
```

### 13.2 使用 curl 获取账户摘要
```bash
curl -X GET http://localhost:8000/api/account/summary \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
```
