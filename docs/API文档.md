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
  - `account_id`：账户ID（必填，TQSDK格式，如SHFE.cu2209）
  - `password`：账户密码（必填，长度至少6位）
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
- **错误示例**：
  ```json
  {
    "code": 1004,
    "msg": "期货代码格式错误，应为TQSDK格式，如SHFE.cu2209",
    "data": null
  }
  ```

### 4.4 测试期货账户
- **接口**：`POST /api/account/future/test`
- **描述**：测试期货账户连接
- **请求参数**：
  - `account_id`：账户ID（必填，TQSDK格式，如SHFE.cu2209）
  - `password`：账户密码（必填，长度至少6位）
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
- **错误示例**：
  ```json
  {
    "code": 1004,
    "msg": "期货代码格式错误，应为TQSDK格式，如SHFE.cu2209",
    "data": {
      "connected": false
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
  - `account_id`：账户ID（必填，6位数字，如600000）
  - `password`：账户密码（必填，长度至少6位）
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
- **错误示例**：
  ```json
  {
    "code": 1004,
    "msg": "股票代码格式错误，应为6位数字，如600000",
    "data": null
  }
  ```

### 4.7 测试股票账户
- **接口**：`POST /api/account/stock/test`
- **描述**：测试股票账户连接
- **请求参数**：
  - `account_id`：账户ID（必填，6位数字，如600000）
  - `password`：账户密码（必填，长度至少6位）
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
- **错误示例**：
  ```json
  {
    "code": 1004,
    "msg": "股票代码格式错误，应为6位数字，如600000",
    "data": {
      "connected": false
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
          "code": "rb2605",
          "market": "future",
          "liquidity": 1.0,
          "trend": 1.0,
          "volatility": 1.0,
          "enabled": true,
          "mode": "sim"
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
- **字段说明**：
  - `symbols[].mode`：交易模式，可选值为 `sim`（模拟盘）或 `real`（实盘），默认为 `sim`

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
  - `symbols`：品种代码列表（必填）
  - `start_date`：开始日期（必填）
  - `end_date`：结束日期（必填）
  - `initial_capital`：初始资金（必填）
  - `password`：系统登录密码（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "task_id": 1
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
      "status": "completed",
      "result_file": "backtest_result.csv",
      "stats": {
        "total_trades": 10,
        "win_rate": 0.6,
        "total_pnl": 1000,
        "max_drawdown": 0.1
      },
      "download_url": "/api/backtest/1/download"
    }
  }
  ```

### 6.3 下载回测结果
- **接口**：`GET /api/backtest/{task_id}/download`
- **描述**：下载回测结果CSV文件
- **认证**：需要JWT Token
- **响应**：CSV文件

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
        "symbol": "rb2605",
        "direction": "long",
        "volume": 2,
        "unrealized_pnl": 100,
        "mode": "sim"
      }
    ]
  }
  ```
- **字段说明**：
  - `mode`：交易模式，值为 `sim`（模拟盘）或 `real`（实盘）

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
        "symbol": "rb2605",
        "direction": "BUY",
        "price": 3500,
        "volume": 2,
        "status": "filled",
        "created_at": "2024-01-01 12:00:00",
        "is_expired": false
      }
    ]
  }
  ```
- **字段说明**：
  - `is_expired`：订单是否过期，值为 `true`（过期）或 `false`（未过期）
  - 过期判断逻辑：非当天创建的未成交订单（status为pending、submitted或partial_filled）会被标记为过期

### 8.2 获取订单列表 V2
- **接口**：`GET /api/orders_v2`
- **描述**：获取订单列表（V2版本）
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "orders": [
        {
          "order_id": "order_1",
          "symbol": "SHFE.cu2608",
          "direction": "BUY",
          "offset": "OPEN",
          "limit_price": 100870,
          "volume_orign": 1,
          "volume_left": 1,
          "status": "ALIVE",
          "insert_time": "2026-04-19 10:00:00",
          "exchange_order_id": "ex_1",
          "is_expired": false
        }
      ]
    }
  }
  ```
- **字段说明**：
  - `is_expired`：订单是否过期，值为 `true`（过期）或 `false`（未过期）
  - 过期判断逻辑：非当天创建的ALIVE状态订单会被标记为过期

### 8.3 过期订单处理逻辑
- **判断标准**：非当天创建的未成交订单会被视为过期
- **时间范围**：以北京时区（Asia/Shanghai）为准，当天指当前日期的00:00:00到23:59:59
- **订单状态**：
  - 过期订单状态：pending、submitted、partial_filled（V1）或 ALIVE（V2）
  - 已成交订单不会被标记为过期
- **前端处理**：过期订单会在前端被过滤，不会显示在交易记录和委托记录中
- **后端处理**：API返回的订单数据包含 `is_expired` 字段，前端可根据此字段进行过滤

## 9. 合规管理接口

### 9.1 获取期货合规信息
- **接口**：`GET /api/compliance/future`
- **描述**：获取期货合规信息
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "status": "confirmed",
      "report_submitted": true,
      "agreement_signed": true,
      "test_record_uploaded": true,
      "confirmation_uploaded": true
    }
  }
  ```

### 9.2 提交期货程序化交易报告
- **接口**：`POST /api/compliance/future/report`
- **描述**：提交期货程序化交易报告
- **认证**：需要JWT Token
- **请求参数**：
  - `strategy_name`：策略名称（必填）
  - `strategy_type`：策略类型（必填）
  - `description`：策略描述（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

### 9.3 签署期货委托协议
- **接口**：`POST /api/compliance/future/agreement`
- **描述**：签署期货委托协议
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

### 9.4 上传期货测试记录
- **接口**：`POST /api/compliance/future/test-record`
- **描述**：上传期货测试记录
- **认证**：需要JWT Token
- **请求参数**：
  - `file`：测试记录文件（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

### 9.5 上传期货确认函
- **接口**：`POST /api/compliance/future/confirmation`
- **描述**：上传期货确认函
- **认证**：需要JWT Token
- **请求参数**：
  - `file`：确认函文件（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

### 9.6 获取股票合规信息
- **接口**：`GET /api/compliance/stock`
- **描述**：获取股票合规信息
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "status": "confirmed",
      "report_submitted": true,
      "agreement_signed": true,
      "test_record_uploaded": true,
      "confirmation_uploaded": true
    }
  }
  ```

### 9.7 提交股票程序化交易报告
- **接口**：`POST /api/compliance/stock/report`
- **描述**：提交股票程序化交易报告
- **认证**：需要JWT Token
- **请求参数**：
  - `strategy_name`：策略名称（必填）
  - `strategy_type`：策略类型（必填）
  - `description`：策略描述（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

### 9.8 签署股票委托协议
- **接口**：`POST /api/compliance/stock/agreement`
- **描述**：签署股票委托协议
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

### 9.9 上传股票测试记录
- **接口**：`POST /api/compliance/stock/test-record`
- **描述**：上传股票测试记录
- **认证**：需要JWT Token
- **请求参数**：
  - `file`：测试记录文件（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

### 9.10 上传股票确认函
- **接口**：`POST /api/compliance/stock/confirmation`
- **描述**：上传股票确认函
- **认证**：需要JWT Token
- **请求参数**：
  - `file`：确认函文件（必填）
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

## 10. 监控接口

### 10.1 获取监控指标
- **接口**：`GET /api/monitor/metrics`
- **描述**：获取系统监控指标，包括API调用统计、系统资源使用情况、交易执行状态等
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "api_calls": {
        "/api/auth/login": {
          "total": 10,
          "success": 8,
          "error": 2,
          "total_duration": 0.5,
          "last_call": "2024-01-01T12:00:00"
        }
      },
      "system": {
        "cpu_usage": 50,
        "memory_usage": 60,
        "disk_usage": 30,
        "connections": 10,
        "timestamp": "2024-01-01T12:00:00"
      },
      "trading": {
        "rb2605": {
          "total": 5,
          "success": 5,
          "error": 0,
          "total_duration": 1.2,
          "last_execution": "2024-01-01T12:00:00"
        }
      },
      "errors": {}
    }
  }
  ```

### 10.2 获取告警列表
- **接口**：`GET /api/monitor/alerts`
- **描述**：获取系统告警列表
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": [
      {
        "id": 1609459200000,
        "title": "CPU使用率过高",
        "message": "CPU使用率: 85%",
        "timestamp": "2024-01-01T12:00:00",
        "status": "unresolved"
      }
    ]
  }
  ```

### 10.3 解决告警
- **接口**：`POST /api/monitor/alerts/{alert_id}/resolve`
- **描述**：解决指定的告警
- **认证**：需要JWT Token
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": null
  }
  ```

### 10.4 健康检查
- **接口**：`GET /health`
- **描述**：系统健康检查
- **响应示例**：
  ```json
  {
    "status": "ok"
  }
  ```

### 10.5 监控API健康检查
- **接口**：`GET /api/monitor/health`
- **描述**：监控API健康检查
- **响应示例**：
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "status": "healthy",
      "system": {
        "cpu_usage": 50,
        "memory_usage": 60,
        "disk_usage": 30,
        "connections": 10,
        "timestamp": "2024-01-01T12:00:00"
      },
      "timestamp": "2024-01-01T12:00:00"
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
