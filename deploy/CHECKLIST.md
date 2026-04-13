# Docker 部署检查清单

## 部署前检查

- [ ] Docker 和 Docker Compose 已安装
- [ ] 基础镜像已拉取（node:18-alpine, python:3.11-slim, nginx:alpine）
- [ ] SSL 证书已放置在 `/home/ubuntu/txquant/ssl/` 目录
- [ ] `.env` 文件已配置（位于 deploy 目录）

## 配置文件检查

### deploy/docker-compose.yml
- [ ] SSL 证书挂载路径：`../ssl:/etc/letsencrypt:ro`
- [ ] 数据卷配置：`txquant-data` 和 `frontend-static`
- [ ] 环境变量正确设置

### backend/Dockerfile
- [ ] pip 镜像源配置：`-i https://pypi.tuna.tsinghua.edu.cn/simple`
- [ ] 不要删除此配置，否则国内网络会超时

### frontend/Dockerfile
- [ ] 构建输出路径：`/backend/static`
- [ ] 最终复制路径：`/usr/share/nginx/html`

### deploy/nginx.conf
- [ ] 域名配置：`txquant.xyz`
- [ ] SSL 证书路径：`/etc/letsencrypt/live/txquant.xyz/`
- [ ] WebSocket 支持：`/ws` 路径

### deploy/.env
- [ ] `JWT_SECRET_KEY` 已修改（生产环境必须）
- [ ] `INITIAL_USERNAME` 和 `INITIAL_PASSWORD` 已设置
- [ ] `LOGIN_RATE_LIMIT_ENABLED` 根据需要设置

## 部署后验证

- [ ] 所有容器状态为 `Up`
  ```bash
  docker ps
  ```
- [ ] 前端可访问：https://txquant.xyz
- [ ] API 健康检查正常：https://txquant.xyz/health
- [ ] API 文档可访问：https://txquant.xyz/docs
- [ ] 数据库文件已创建：`docker exec txquant-api ls -la /app/data/txquant.db`
- [ ] 上传目录已创建：`docker exec txquant-api ls -la /app/data/uploads`

## 数据持久化验证

- [ ] 数据卷 `deploy_txquant-data` 存在
- [ ] 数据卷 `deploy_frontend-static` 存在
- [ ] 重启容器后数据不丢失

## 常见问题

### 问题 1：镜像拉取超时
**解决方案**：使用国内镜像源拉取基础镜像
```bash
docker pull docker.1ms.run/library/node:18-alpine
docker pull docker.1ms.run/library/python:3.11-slim
docker pull docker.1ms.run/library/nginx:alpine
docker tag docker.1ms.run/library/node:18-alpine node:18-alpine
docker tag docker.1ms.run/library/python:3.11-slim python:3.11-slim
docker tag docker.1ms.run/library/nginx:alpine nginx:alpine
```

### 问题 2：pip 安装超时
**解决方案**：backend/Dockerfile 已配置清华镜像源，无需修改

### 问题 3：nginx 启动失败
**解决方案**：检查 SSL 证书是否存在
```bash
ls -la /home/ubuntu/txquant/ssl/live/txquant.xyz/
```

### 问题 4：环境变量未生效
**解决方案**：确保 .env 文件在 deploy 目录下
```bash
cat /home/ubuntu/txquant/deploy/.env
```

### 问题 5：容器无法启动
**解决方案**：查看详细日志
```bash
docker-compose -f deploy/docker-compose.yml logs
```

## 迁移部署步骤

1. 备份当前数据
```bash
docker run --rm -v deploy_txquant-data:/data -v $(pwd):/backup alpine tar czf /backup/txquant-data-backup.tar.gz /data
```

2. 在新服务器上执行"部署前检查"

3. 拉取代码
```bash
git clone <repository-url> txquant
cd txquant
```

4. 复制 SSL 证书到 `/home/ubuntu/txquant/ssl/`

5. 配置环境变量
```bash
cd deploy
cp .env.example .env
# 编辑 .env 文件
```

6. 拉取基础镜像（见"问题 1"解决方案）

7. 启动服务
```bash
cd ..
docker-compose -f deploy/docker-compose.yml up -d --build
```

8. 执行"部署后验证"

9. 恢复数据（如需要）
```bash
docker run --rm -v deploy_txquant-data:/data -v $(pwd):/backup alpine tar xzf /backup/txquant-data-backup.tar.gz -C /
```

## 端口说明

| 端口 | 服务 | 说明 |
|------|------|------|
| 80 | Nginx | HTTP（自动重定向到 HTTPS） |
| 443 | Nginx | HTTPS |
| 8000 | FastAPI | 内部端口，不对外暴露 |

## 默认登录凭据

- 用户名：admin
- 密码：Admin123456!

**安全提示**：首次登录后请立即修改密码！
