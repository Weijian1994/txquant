# 天行量化系统

## 项目概述

天行量化是一个为个人投资者设计的量化交易系统，提供自适应市场阶段的交易策略，降低程序化交易门槛，同时满足监管合规要求。

### 核心功能

- **用户认证**：登录、密码修改、自动登录
- **首页**：资产总览、策略总开关、持仓列表、批量平仓
- **品种配置**：增删改查品种参数、独立开关、风控设置
- **账户绑定**：期货账户信息填写、测试连接、保存
- **股票交易**：股票账户支持、股票品种配置、股票持仓管理
- **合规管理**：期货合规四步流程（报告、协议、测试记录、确认函）
- **回测任务管理**：选择品种、日期、资金、运行回测、查看详细回测报告
- **个人设置**：头像上传、修改用户名、修改密码
- **实时数据推送**：WebSocket推送资产、持仓变动
- **系统监控**：实时监控系统状态、交易执行、策略运行
- **告警通知**：系统异常、风险度过高、交易执行失败等告警

### 中国市场特有功能

- **A股交易支持**：支持A股市场股票交易，包括涨跌停板限制、交易时间等规则
- **期货交割月管理**：针对四大交易所（上期所、大商所、郑商所、广期所）的不同交割月规则进行管理
- **中国市场风控规则**：包括涨跌停板限制、持仓限制、交易时间等中国市场特有规则
- **市场监控**：实时监控中国市场的交易时间和状态
- **交割月提醒**：提前提醒用户临近交割月的品种，避免违反交割规则

### 技术栈

- **后端**：FastAPI、SQLAlchemy、JWT、WebSocket、TQSDK、AKShare
- **前端**：Vue 3、TypeScript、Vant、Pinia、Vue Router
- **数据库**：SQLite（支持其他数据库）
- **缓存**：Redis（支持内存缓存降级）
- **数据科学**：Pandas、NumPy、Matplotlib、Seaborn
- **部署**：Docker、Nginx

## 快速开始

### 环境要求

- Python 3.10+
- Node.js 16+
- Docker（可选，用于部署）

### 后端安装

1. 进入后端目录

```bash
cd backend
```

1. 安装依赖

```bash
pip install -r requirements.txt
```

1. 配置环境变量
   创建 `.env` 文件，填写以下内容：

```env
# 数据库连接字符串
DATABASE_URL=sqlite:///./txquant.db

# JWT密钥，生产环境请使用强随机字符串
JWT_SECRET_KEY=change-me-in-production

# 初始用户名和密码
INITIAL_USERNAME=admin
INITIAL_PASSWORD=Admin123456!

# Redis配置（推荐）
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_DB=0
REDIS_PASSWORD=

# 告警通知配置（可选）
ALERT_TYPE=dingtalk
ALERT_WEBHOOK_URL=

# 登录限流设置
LOGIN_RATE_LIMIT_ENABLED=false
```

1. 启动后端服务

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 前端安装

1. 进入前端目录

```bash
cd frontend
```

1. 安装依赖

```bash
npm install
```

1. 启动开发服务器

```bash
npm run dev
```

### Docker部署

1. 进入项目根目录
2. 启动容器

```bash
docker-compose -f deploy/docker-compose.yml up -d
```

1. 访问系统
   - 前端：<http://localhost>
   - 后端API：<http://localhost/api>
   - API文档：<http://localhost/docs>

## 使用指南

### 1. 登录系统

- 用户名：admin
- 密码：Admin123456!

### 2. 绑定期货账户

1. 进入「我的」页面
2. 点击「管理账户」
3. 填写期货账户信息
4. 点击「测试连接」确认连接成功
5. 点击「保存」按钮，输入密码确认

### 3. 配置交易品种

1. 进入「品种配置」页面
2. 点击「+ 添加品种」添加交易品种
3. 选择市场类型：期货或股票
   - 期货品种格式：如 rb2605
   - 股票品种格式：如 600519.SH（上海）或 000001.SZ（深圳）
4. 调整品种的流动性、趋势性、波动性系数
5. 启用/禁用特定品种
6. 设置风控参数（单品种最大持仓、每日亏损限额）
7. 点击「保存」按钮，输入密码确认

### 4. 启动策略

1. 进入首页
2. 点击「策略总开关」
3. 输入密码确认
4. 策略状态变为「运行中」

### 5. 运行回测

1. 进入「回测任务管理」页面
2. 选择要回测的品种
3. 设置回测日期范围和初始资金
4. 点击「运行回测」，输入密码确认
5. 等待回测完成，查看详细回测报告
6. 分析回测结果，包括：
   - 基本统计指标（胜率、盈亏比、总盈亏等）
   - 高级统计指标（夏普比率、索提诺比率、卡马比率等）
   - 按市场阶段和交易角色的分析
   - 可视化图表（累计盈亏曲线、盈亏分布等）

### 6. 完成合规流程

1. 进入「我的」页面
2. 点击「期货合规」标签
3. 按顺序完成以下步骤：
   - 填写程序化交易报告
   - 签署委托协议
   - 上传测试记录
   - 上传确认函

## API文档

### 认证相关

- `POST /api/auth/login` - 用户登录
- `PUT /api/auth/password` - 修改密码
- `GET /api/auth/status` - 登录状态

### 策略相关

- `GET /api/strategies` - 获取策略配置
- `PUT /api/strategies` - 更新策略配置
- `POST /api/strategies/start-all` - 启动所有策略
- `POST /api/strategies/pause-all` - 暂停所有策略

### 账户相关

- `GET /api/account/summary` - 获取账户摘要
- `GET /api/account/future` - 获取期货账户信息
- `PUT /api/account/future` - 更新期货账户信息
- `POST /api/account/future/test` - 测试期货账户连接

### 合规相关

- `GET /api/compliance/future` - 获取期货合规信息
- `POST /api/compliance/future/report` - 提交程序化交易报告
- `POST /api/compliance/future/agreement` - 签署委托协议
- `POST /api/compliance/future/test-record` - 上传测试记录
- `POST /api/compliance/future/confirmation` - 上传确认函

### 回测相关

- `POST /api/backtest` - 提交回测任务
- `GET /api/backtest/{task_id}` - 获取回测结果

### 用户相关

- `GET /api/user/me` - 获取当前用户信息
- `POST /api/user/avatar` - 上传头像
- `PUT /api/user/username` - 修改用户名

### 持仓和订单

- `GET /api/positions` - 获取持仓列表
- `POST /api/orders/close` - 平仓

### WebSocket

- `ws://localhost/ws?token={token}` - 实时数据推送

## 项目结构

```
txquant/
├── backend/          # 后端代码
│   ├── app/          # FastAPI应用
│   │   ├── api/       # API路由
│   │   ├── core/      # 核心功能（监控、告警、安全等）
│   │   ├── db/        # 数据库配置
│   │   ├── models/    # 数据模型
│   │   ├── services/  # 业务服务
│   │   └── main.py    # 应用入口
│   ├── akshare/      # 数据接口库
│   ├── executor/      # 交易执行器
│   ├── engine/        # 策略引擎和回测引擎
│   │   ├── backtest_analyzer.py  # 回测结果分析工具
│   ├── tests/        # 测试代码
│   └── requirements.txt
├── frontend/         # 前端代码
│   ├── src/          # Vue源代码
│   │   ├── api/       # API调用
│   │   ├── components/  # 组件
│   │   ├── views/     # 页面
│   │   ├── store/     # 状态管理
│   │   └── main.ts    # 应用入口
│   └── package.json
├── deploy/           # 部署配置
│   ├── docker-compose.yml
│   └── nginx.conf
├── strategy/         # 交易策略
└── docs/             # 项目文档
```

## 数据版本

- **品种特性数据版本**：2026-03-30
- **覆盖品种**：40个常见期货品种（上期所、大商所、郑商所、广期所、能源中心）
- **数据更新**：由开发团队定期维护，用户只需执行 `git pull` 和重新初始化数据库
- **详细说明**：见 `docs/品种数据维护计划.md`

## 注意事项

1. **安全**：生产环境中请修改JWT密钥和初始密码
2. **合规**：期货实盘交易前请确保完成所有合规步骤
3. **性能**：WebSocket连接可能会在网络不稳定时自动重连
4. **数据**：回测数据基于AKShare，可能存在延迟
5. **兼容性**：前端支持iOS Safari、Android Chrome、微信内置浏览器

## 故障排查

1. **登录失败**：检查用户名密码是否正确，查看登录限流设置
2. **连接失败**：检查网络连接，确认账户信息正确
3. **回测失败**：检查品种代码格式，确保日期范围合理
4. **WebSocket断开**：检查网络连接，系统会自动重连
5. **API错误**：查看后端日志，检查参数是否正确

## 许可证

MIT License

## 联系方式

如有问题或建议，请联系项目维护者。
