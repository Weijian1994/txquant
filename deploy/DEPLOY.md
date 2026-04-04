# Docker 部署说明

## 前置要求

1. Docker 和 Docker Compose 已安装
2. SSL 证书已放置在 `/home/ubuntu/txquant/ssl/` 目录（Let's Encrypt 格式）
3. 基础镜像已拉取（首次部署需要）

## 首次部署

### 1. 拉取基础镜像（解决网络问题）

```bash
# 从国内镜像源拉取基础镜像
docker pull docker.1ms.run/library/node:18-alpine
docker pull docker.1ms.run/library/python:3.11-slim
docker pull docker.1ms.run/library/nginx:alpine

# 给镜像打 tag
docker tag docker.1ms.run/library/node:18-alpine node:18-alpine
docker tag docker.1ms.run/library/python:3.11-slim python:3.11-slim
docker tag docker.1ms.run/library/nginx:alpine nginx:alpine
```

### 2. 配置环境变量

```bash
cd /home/ubuntu/txquant/deploy
cp .env.example .env
# 编辑 .env 文件，修改 JWT_SECRET_KEY 等配置
```

### 3. 启动服务

```bash
cd /home/ubuntu/txquant
docker-compose -f deploy/docker-compose.yml up -d --build
```

### 4. 验证部署

```bash
# 检查容器状态
docker ps

# 测试访问
curl -sk https://localhost/health
```

## 关键配置说明

### backend/Dockerfile

- 已配置清华 pip 镜像源，解决国内网络问题
- 不要删除 `-i https://pypi.tuna.tsinghua.edu.cn/simple` 参数

### frontend/Dockerfile

- Vite 构建输出到 `../backend/static`
- 最终静态文件复制到 `/usr/share/nginx/html`

### deploy/docker-compose.yml

- SSL 证书挂载路径：`../ssl:/etc/letsencrypt:ro`
- 数据持久化卷：`txquant-data`（数据库和上传文件）
- 前端静态文件卷：`frontend-static`

### deploy/nginx.conf

- 配置域名：`txquant.xyz`
- HTTP 自动重定向到 HTTPS
- WebSocket 支持路径：`/ws`

## 日常运维

### 重启服务

```bash
cd /home/ubuntu/txquant
docker-compose -f deploy/docker-compose.yml restart
```

### 查看日志

```bash
# 所有服务日志
docker-compose -f deploy/docker-compose.yml logs -f

# 单个服务日志
docker logs txquant-api
docker logs txquant-frontend
docker logs txquant-nginx
```

### 更新代码后重新部署

```bash
cd /home/ubuntu/txquant
git pull
docker-compose -f deploy/docker-compose.yml up -d --build
```

### 备份数据

```bash
# 备份数据库卷
docker run --rm -v txquant-data:/data -v $(pwd):/backup alpine tar czf /backup/txquant-data-backup.tar.gz /data
```

## 故障排查

### 1. 镜像拉取超时

使用国内镜像源拉取基础镜像（见"首次部署"步骤1）

### 2. pip 安装超时

backend/Dockerfile 已配置清华镜像源，无需修改

### 3. nginx 启动失败

检查 SSL 证书是否存在：
```bash
ls -la /home/ubuntu/txquant/ssl/live/txquant.xyz/
```

### 4. 容器无法启动

```bash
# 查看详细错误
docker-compose -f deploy/docker-compose.yml logs

# 重新构建
docker-compose -f deploy/docker-compose.yml up -d --build --force-recreate
```

## 端口说明

| 端口 | 服务 | 说明 |
|------|------|------|
| 80 | Nginx | HTTP（自动重定向到 HTTPS） |
| 443 | Nginx | HTTPS |
| 8000 | FastAPI | 内部端口，不对外暴露 |

## 访问地址

- 前端：https://txquant.xyz
- API 文档：https://txquant.xyz/docs
- 健康检查：https://txquant.xyz/health

## 默认登录凭据

- 用户名：admin
- 密码：Aimbobox00!?

**安全提示**：首次登录后请立即修改密码！
