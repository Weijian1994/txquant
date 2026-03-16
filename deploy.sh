#!/bin/bash

echo "开始部署天行量化系统..."

# 创建数据目录
mkdir -p /home/ubuntu/txquant/data/uploads

# 构建后端镜像
echo "构建后端镜像..."
cd /home/ubuntu/txquant/backend
docker build -t txquant-backend .

# 构建前端镜像
echo "构建前端镜像..."
cd /home/ubuntu/txquant/frontend
docker build -t txquant-frontend .

# 停止并删除旧容器
echo "停止旧容器..."
docker stop txquant-api txquant-frontend txquant-nginx 2>/dev/null || true
docker rm txquant-api txquant-frontend txquant-nginx 2>/dev/null || true

# 创建网络
echo "创建Docker网络..."
docker network create txquant-network 2>/dev/null || true

# 启动后端容器
echo "启动后端容器..."
docker run -d \
  --name txquant-api \
  --network txquant-network \
  --restart unless-stopped \
  -v txquant-data:/app/data \
  -e DATABASE_URL=sqlite:///./data/txquant.db \
  -e UPLOAD_DIR=/app/data/uploads \
  -e JWT_SECRET_KEY=your-super-secret-jwt-key-change-this-in-production \
  -e INITIAL_USERNAME=admin \
  -e INITIAL_PASSWORD=admin123 \
  -e LOGIN_RATE_LIMIT_ENABLED=false \
  txquant-backend

# 启动前端容器
echo "启动前端容器..."
docker run -d \
  --name txquant-frontend \
  --network txquant-network \
  --restart unless-stopped \
  txquant-frontend

# 启动Nginx容器
echo "启动Nginx容器..."
docker run -d \
  --name txquant-nginx \
  --network txquant-network \
  --restart unless-stopped \
  -p 80:80 \
  -p 443:443 \
  -v /home/ubuntu/txquant/deploy/nginx.conf:/etc/nginx/conf.d/default.conf:ro \
  nginx:alpine

echo "部署完成！"
echo "访问地址: http://localhost"
echo "默认用户名: admin"
echo "默认密码: admin123"
