#!/bin/bash

# 天行量化系统部署脚本
# 使用前请先配置环境变量文件 .env

echo "开始部署天行量化系统..."

# 检查环境变量文件
if [ -f "/home/ubuntu/txquant/backend/.env" ]; then
    echo "加载环境变量..."
    # 安全加载环境变量，避免特殊字符问题
    set -a
    source /home/ubuntu/txquant/backend/.env
    set +a
else
    echo "警告: 未找到 .env 文件，将使用默认配置"
    echo "建议: 复制 backend/.env.example 为 backend/.env 并修改配置"
fi

# 设置默认值（生产环境必须修改）
JWT_SECRET_KEY=${JWT_SECRET_KEY:-"$(openssl rand -base64 32)"}
INITIAL_USERNAME=${INITIAL_USERNAME:-"admin"}
INITIAL_PASSWORD=${INITIAL_PASSWORD:-"$(openssl rand -base64 12)"}

# 创建数据目录
mkdir -p /home/ubuntu/txquant/data/uploads

# 删除旧镜像（避免积累多个版本）
echo "删除旧镜像..."
docker rmi txquant-backend txquant-frontend 2>/dev/null || true

# 构建后端镜像
echo "构建后端镜像..."
cd /home/ubuntu/txquant
docker build -t txquant-backend -f backend/Dockerfile .

# 构建前端镜像
echo "构建前端镜像..."
cd /home/ubuntu/txquant/frontend
docker build -t txquant-frontend .

# 停止并删除旧容器
echo "停止旧容器..."
docker stop txquant-api txquant-frontend txquant-nginx 2>/dev/null || true
docker rm -f txquant-api txquant-frontend txquant-nginx 2>/dev/null || true

# 创建网络
echo "创建Docker网络..."
docker network create txquant-network 2>/dev/null || true

# 启动后端容器（使用host网络以支持TQSDK实盘连接）
echo "启动后端容器（host网络模式）..."
docker run -d \
  --name txquant-api \
  --network host \
  --restart unless-stopped \
  --privileged \
  -v /etc/localtime:/etc/localtime:ro \
  -v txquant-data:/app/data \
  -e DATABASE_URL="sqlite:///./data/txquant.db" \
  -e UPLOAD_DIR="/app/data/uploads" \
  -e JWT_SECRET_KEY="${JWT_SECRET_KEY}" \
  -e ENCRYPTION_KEY="${ENCRYPTION_KEY}" \
  -e INITIAL_USERNAME="${INITIAL_USERNAME}" \
  -e INITIAL_PASSWORD="${INITIAL_PASSWORD}" \
  -e LOGIN_RATE_LIMIT_ENABLED="${LOGIN_RATE_LIMIT_ENABLED:-false}" \
  -e APP_ENV="${APP_ENV:-prod}" \
  -e ALLOWED_ORIGINS="${ALLOWED_ORIGINS}" \
  -e TRADING_ENABLED="${TRADING_ENABLED:-false}" \
  -e AUTO_START_TRADING_ENGINE="${AUTO_START_TRADING_ENGINE:-false}" \
  -e FUTURE_SIM_ACCOUNT_ID="${FUTURE_SIM_ACCOUNT_ID}" \
  -e FUTURE_SIM_PASSWORD="${FUTURE_SIM_PASSWORD}" \
  -e FUTURE_REAL_ACCOUNT_ID="${FUTURE_REAL_ACCOUNT_ID}" \
  -e FUTURE_REAL_PASSWORD="${FUTURE_REAL_PASSWORD}" \
  -e TQ_AUTH_USERNAME="${TQ_AUTH_USERNAME}" \
  -e TQ_AUTH_PASSWORD="${TQ_AUTH_PASSWORD}" \
  -e TQ_FUTURE_COMPANY="${TQ_FUTURE_COMPANY}" \
  -e PRICE_SERVICE_MODE="${PRICE_SERVICE_MODE:-auto}" \
  -e DISABLE_PROXY_FOR_TQSDK="${DISABLE_PROXY_FOR_TQSDK:-false}" \
  -e TQSDK_CONNECT_TIMEOUT_SECONDS="${TQSDK_CONNECT_TIMEOUT_SECONDS:-30}" \
  -e TQSDK_UPDATE_DEADLINE_SECONDS="${TQSDK_UPDATE_DEADLINE_SECONDS:-0.5}" \
  -e TQSDK_TD_URL_OVERRIDE="${TQSDK_TD_URL_OVERRIDE}" \
  -e ENABLE_TRADING_DAY_CHECK="${ENABLE_TRADING_DAY_CHECK:-false}" \
  -e ORDER_TIMEOUT_SECONDS="${ORDER_TIMEOUT_SECONDS:-300}" \
  -e ENABLE_AUTO_CANCEL="${ENABLE_AUTO_CANCEL:-true}" \
  -e REAL_TRADING_MODE="${REAL_TRADING_MODE:-armed}" \
  -e REAL_TRADING_MARGIN_SAFETY_FACTOR="${REAL_TRADING_MARGIN_SAFETY_FACTOR:-1.05}" \
  -e REAL_TRADING_MIN_AVAILABLE_BUFFER="${REAL_TRADING_MIN_AVAILABLE_BUFFER:-0}" \
  -e ALERT_TYPE="${ALERT_TYPE:-dingtalk}" \
  -e ALERT_WEBHOOK_URL="${ALERT_WEBHOOK_URL}" \
  -e MONITOR_INTERVAL="${MONITOR_INTERVAL:-60}" \
  -e ALERT_COOLDOWN="${ALERT_COOLDOWN:-180}" \
  -e TZ="Asia/Shanghai" \
  txquant-backend

# 启动前端容器（暴露端口8080到主机）
echo "启动前端容器..."
docker run -d \
  --name txquant-frontend \
  -p 8080:80 \
  --network txquant-network \
  --restart unless-stopped \
  txquant-frontend

# 启动Nginx容器（使用host网络模式）
echo "启动Nginx容器（host网络模式）..."
docker run -d \
  --name txquant-nginx \
  --network host \
  --restart unless-stopped \
  -v /home/ubuntu/txquant/deploy/nginx.conf:/etc/nginx/conf.d/default.conf:ro \
  -v /home/ubuntu/txquant/ssl:/etc/letsencrypt:ro \
  nginx:alpine

echo ""
echo "=========================================="
echo "部署完成！"
echo "=========================================="
echo "访问地址: http://localhost"
echo "用户名: ${INITIAL_USERNAME}"
echo "密码: ${INITIAL_PASSWORD}"
echo ""
echo "⚠️  安全提示:"
echo "1. 请立即使用上述凭据登录并修改密码"
echo "2. 建议将 JWT_SECRET_KEY 保存到安全的地方"
echo "3. 生产环境请务必使用强密码"
echo "=========================================="
