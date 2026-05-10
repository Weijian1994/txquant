#!/bin/bash

# 天行量化部署脚本
# 使用方式: ./deploy.sh [--clean] [--no-cache]

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 参数处理
CLEAN=false
NO_CACHE=false

while [[ "$#" -gt 0 ]]; do
    case $1 in
        --clean) CLEAN=true ;;
        --no-cache) NO_CACHE=true ;;
        *) echo "Unknown parameter: $1"; exit 1 ;;
    esac
    shift
done

echo -e "${YELLOW}=========================================${NC}"
echo -e "${YELLOW}      天行量化部署脚本${NC}"
echo -e "${YELLOW}=========================================${NC}"

# 检查是否在 deploy 目录
if [ ! -f "docker-compose.yml" ]; then
    echo -e "${RED}错误: 请在 deploy 目录运行此脚本${NC}"
    exit 1
fi

# 停止并删除旧容器
echo -e "\n${GREEN}1/5. 停止并删除旧容器...${NC}"
docker compose down

# 清理旧镜像（如果指定 --clean 参数）
if [ "$CLEAN" = true ]; then
    echo -e "\n${GREEN}2/5. 删除旧镜像...${NC}"
    docker rmi -f $(docker images "deploy-*" -q) 2>/dev/null || true
    docker rmi -f $(docker images "txquant-*" -q) 2>/dev/null || true
fi

# 清理构建缓存（如果指定 --no-cache 参数）
if [ "$NO_CACHE" = true ]; then
    echo -e "\n${GREEN}3/5. 清理构建缓存...${NC}"
    docker builder prune -f
fi

# 构建并启动新容器
echo -e "\n${GREEN}4/5. 构建并启动容器...${NC}"
if [ "$NO_CACHE" = true ]; then
    docker compose build --no-cache
    docker compose up -d
else
    docker compose up -d --build
fi

# 等待容器启动
echo -e "\n${GREEN}5/5. 等待容器启动...${NC}"
sleep 10

# 检查容器状态
echo -e "\n${YELLOW}=========================================${NC}"
echo -e "${YELLOW}              部署结果${NC}"
echo -e "${YELLOW}=========================================${NC}"
docker compose ps

# 检查健康状态
echo -e "\n${YELLOW}健康检查:${NC}"
curl -s http://localhost/health || echo "健康检查失败"

echo -e "\n${GREEN}部署完成!${NC}"