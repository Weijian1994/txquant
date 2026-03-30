# 天行量化 · 后端

FastAPI + SQLite，提供认证、策略配置、账户绑定、合规、回测、WebSocket 等接口。

## 环境

- Python 3.10+
- 建议使用虚拟环境：`python -m venv .venv`，然后 `.venv\Scripts\activate`（Windows）

## 安装与运行

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

**本地联调**：前端默认将 `/api` 代理到 `http://127.0.0.1:8000`。请先在本机启动后端（端口 8000），再启动前端（如 `npm run dev`，默认 5173）。若登录等接口出现 429 或连接失败，请确认后端已启动且 8000 端口未被占用。

## 首次使用

- **首次部署创建账号**：若 `users` 表为空，启动时会自动创建初始用户。方式一：设置环境变量 `INITIAL_USERNAME`、`INITIAL_PASSWORD`（生产建议必设）；未设置时开发环境默认创建 `alex` / `123456`。
- 健康检查：`GET /health`
- 登录：`POST /api/auth/login`，请求体 `{"username":"alex","password":"123456"}`，返回 `data.token`，后续请求在 Header 带 `Authorization: Bearer <token>`。

## 运行自测

在 backend 目录执行（若提示 `ModuleNotFoundError: No module named 'app'`，先设置 `PYTHONPATH` 为 backend 目录）：

```bash
pytest
```

使用独立测试库 `test_txquant.db`，覆盖健康检查、登录成功/失败、策略、回测等接口。登录相关：`test_login_success`（alex/123456 返回 200 与 token）、`test_login_fail`（错误密码返回 code 1003）。

## 登录失败排查

1. **若出现 429**：本仓库当前登录接口**不会**返回 429。说明响应 8000 的并非当前代码（旧进程未重启或 8000 被其他服务占用）。请关掉旧后端后重新启动：本机执行 `uvicorn app.main:app --host 0.0.0.0 --port 8000`；Docker 执行 `docker compose down` 后 `docker compose up -d --build`。再验证下方两步。
2. **确认请求打到哪个后端**：浏览器打开 `http://localhost:8000/api/auth/status`（本机 uvicorn）或 `http://localhost/api/auth/status`（Docker Nginx 80）。应返回 `{"ok":true,"rate_limit_enabled":false}`。若 8000 打不开而你能访问页面，说明前端可能连的是 80，需在 frontend 目录建 `.env` 写 `VITE_PROXY_TARGET=http://127.0.0.1:80` 并重启 `npm run dev`。
3. **直接用接口测登录**（PowerShell）：`Invoke-RestMethod -Uri "http://localhost:8000/api/auth/login" -Method POST -ContentType "application/json" -Body '{"username":"alex","password":"123456"}'`。若返回 `code:0` 和 `data.token` 说明后端正常，问题在前端或代理；若 `code:1003` 说明用户名或密码错误或库里无该用户。

## 环境变量（可选）

- `DATABASE_URL`：数据库 URL，默认 `sqlite:///./txquant.db`
- `JWT_SECRET_KEY`：JWT 密钥
- `ENCRYPTION_KEY`：Fernet 密钥（账户密码加密），空则仅 base64
- `UPLOAD_DIR`：上传目录，默认 `./uploads`
- `INITIAL_USERNAME`、`INITIAL_PASSWORD`：首次启动且无用户时创建的初始账号（生产建议设置）
- `LOGIN_RATE_LIMIT_ENABLED`：是否开启登录失败限流，默认 `false`。设为 `true` 时同一 IP 在 15 分钟内失败 5 次会返回 429（code 9000）
- `LOGIN_RATE_LIMIT_MAX_FAILURES`、`LOGIN_RATE_LIMIT_WINDOW_SECONDS`：限流阈值与窗口秒数（默认 5 次、900 秒）

## 备份与迁移

- **备份**：建议每日备份 SQLite 文件（`DATABASE_URL` 指向的路径，默认 `./txquant.db`）与上传目录（`UPLOAD_DIR`，默认 `./uploads`）。示例（Linux）：`tar -czvf backup-$(date +%Y%m%d).tar.gz txquant.db uploads/`；可用 cron 定时执行。
- **迁移**：生产环境发布时在项目根目录执行 `alembic upgrade head` 应用待执行的迁移。**回滚**：先备份数据库后执行 `alembic downgrade -1`（回退一个版本）。建议每次迁移前先备份数据库。

## 推送通知（Web Push）

支持 iOS Safari PWA 推送通知，用于交易提醒（止盈止损、开仓平仓）。

### 首次部署配置

1. **生成 VAPID 密钥**（必需）：
   ```bash
   python scripts/generate_vapid_keys.py
   ```
   生成的 `vapid_keys.txt` 包含公钥和私钥，**不要提交到版本控制**。

2. **前端构建**（输出到 backend/static）：
   ```bash
   cd ../frontend
   npm install
   npm run build
   ```

3. **HTTPS 配置**（必需）：
   Web Push 要求 HTTPS，生产环境请配置 SSL 证书。

### 环境变量

- `VAPID_PRIVATE_KEY`：VAPID 私钥（可选，优先于文件）

### 测试推送

1. 在 iPhone Safari 打开应用
2. 添加到主屏幕（PWA）
3. 登录后自动请求通知权限
4. 执行交易或触发止盈止损时收到推送

## 策略引擎

独立进程占位见 `engine/runner.py`。完整实现需按设计文档接入 TQSDK、轮询策略表、调用策略核心并写回 DB。部署时可用 supervisor 或 systemd 守护，崩溃自动重启（示例见 `deploy/supervisor_engine.conf`）。

## 交割月管理

系统内置交割月管理功能，支持五大交易所（上期所、大商所、郑商所、广期所、能源中心）的交割规则：

- **自然人持仓限制**：大商所、郑商所、广期所的自然人客户需在交割月前平仓
- **上期所规则**：自然人客户可以进入交割月
- **持仓调整**：燃料油等品种需要调整为整数倍持仓

## 品种特性数据库

系统包含 41 个期货品种的特性数据，基于 2026 年最新交易所规则：

- **基础信息**：合约乘数、最小变动价位、保证金率、涨跌停板幅度
- **交易规则**：夜盘交易时间、品种类别、波动等级
- **数据维护**：
  1. 首次运行：`python scripts/init_instruments.py` 初始化数据库
  2. 数据更新：`python scripts/quick_update.py` 快速更新数据
  3. 维护计划：详见 `docs/品种数据维护计划.md`

## 数据版本

- **当前版本**：2026-03-30
- **更新记录**：已修正 8 个品种的默认值（ag、MA、TA、FG、i、j、jm、lc）
