# 天行量化系统 - 生产环境部署完成

## 部署状态 ✅

所有服务已成功部署并运行在生产环境中，已配置HTTPS安全访问。

## 访问信息

- **HTTPS访问地址**: https://txquant.xyz
- **HTTP访问地址**: http://txquant.xyz (自动重定向到HTTPS)
- **后端API地址**: https://txquant.xyz/api
- **健康检查**: https://txquant.xyz/health

## SSL证书信息

- **证书颁发机构**: Let's Encrypt
- **证书域名**: txquant.xyz, www.txquant.xyz
- **证书有效期**: 90天 (2026-06-14到期)
- **自动续期**: 已配置每月1号凌晨3点自动续期
- **证书位置**: /home/ubuntu/txquant/ssl

## 默认登录信息

- **用户名**: admin
- **密码**: Aimbobox00!?

⚠️ **重要**: 首次登录后请立即修改默认密码！

## 部署的服务

### 1. 前端服务 (txquant-frontend)
- 镜像: txquant-frontend:latest
- 端口: 80 (内部)
- 状态: ✅ 运行中
- 功能: 提供静态前端页面

### 2. 后端API服务 (txquant-api)
- 镜像: txquant-backend:latest
- 端口: 8000 (内部)
- 状态: ✅ 运行中
- 功能: FastAPI后端服务

### 3. Nginx反向代理 (txquant-nginx)
- 镜像: nginx:alpine
- 端口: 80 (HTTP), 443 (HTTPS)
- 状态: ✅ 运行中
- 功能: 统一入口，代理前端和后端请求，HTTPS加密

## 测试结果

✅ 健康检查通过
✅ 前端页面加载正常 (HTTP 200)
✅ HTTPS访问正常 (HTTP/2 200)
✅ HTTP自动重定向到HTTPS (301)
✅ 用户登录功能正常
✅ JWT Token生成正常
✅ API路由正常响应
✅ SSL证书配置成功

## 数据持久化

- 数据存储在Docker volume: `txquant-data`
- 数据库文件: `/app/data/txquant.db`
- 上传文件: `/app/data/uploads/`

## 管理命令

### 查看容器状态
```bash
docker ps | grep txquant
```

### 查看日志
```bash
# 前端日志
docker logs txquant-frontend

# 后端日志
docker logs txquant-api

# Nginx日志
docker logs txquant-nginx
```

### 重启服务
```bash
# 重启所有服务
docker restart txquant-api txquant-frontend txquant-nginx

# 重启单个服务
docker restart txquant-api
```

### 停止服务
```bash
docker stop txquant-api txquant-frontend txquant-nginx
```

### 启动服务
```bash
docker start txquant-api txquant-frontend txquant-nginx
```

## SSL证书管理

### 证书信息
- 证书位置: `/home/ubuntu/txquant/ssl`
- 证书有效期: 90天
- 到期时间: 2026-06-14

### 自动续期
- 续期脚本: `/home/ubuntu/txquant/renew-ssl.sh`
- 续期时间: 每月1号凌晨3点
- 日志文件: `/var/log/ssl-renewal.log`

### 手动续期证书
```bash
# 手动续期证书
bash /home/ubuntu/txquant/renew-ssl.sh

# 查看证书详情
docker run --rm -v /home/ubuntu/txquant/ssl:/etc/letsencrypt certbot/certbot certificates
```

### 查看自动续期任务
```bash
crontab -l
```

## 下一步建议

### 1. 修改默认密码
首次登录后请立即修改默认密码以确保安全。

### 2. 配置生产环境变量
根据实际需求修改以下环境变量：
- `JWT_SECRET_KEY`: JWT密钥（生产环境必须修改）
- `INITIAL_USERNAME`: 初始用户名
- `INITIAL_PASSWORD`: 初始密码
- `LOGIN_RATE_LIMIT_ENABLED`: 登录限流开关

### 3. 监控和日志
建议配置日志收集和监控系统，及时发现和处理问题。

### 4. 备份策略
定期备份数据库文件和上传文件：
```bash
# 备份数据库
docker exec txquant-api cp /app/data/txquant.db /backup/txquant_$(date +%Y%m%d).db

# 备份上传文件
docker exec txquant-api tar -czf /backup/uploads_$(date +%Y%m%d).tar.gz /app/data/uploads
```

### 5. 域名和DNS
- 确保域名 `txquant.xyz` 正确解析到服务器IP
- 建议配置CDN加速静态资源访问
- 考虑配置DNS防护和DDoS防护

## 注意事项

1. **安全性**: 生产环境必须修改默认密码和JWT密钥
2. **端口冲突**: 确保8080端口未被其他服务占用
3. **资源监控**: 定期检查容器资源使用情况
4. **日志管理**: 定期清理日志文件，避免磁盘空间不足
5. **数据备份**: 建立定期备份机制，防止数据丢失

## 故障排查

### 服务无法启动
```bash
# 查看容器日志
docker logs txquant-api
docker logs txquant-frontend
docker logs txquant-nginx
```

### 无法访问前端
1. 检查Nginx容器状态: `docker ps | grep txquant-nginx`
2. 检查端口是否正确: `netstat -tlnp | grep -E "80|443"`
3. 查看Nginx日志: `docker logs txquant-nginx`
4. 检查域名解析: `nslookup txquant.xyz`

### HTTPS访问失败
1. 检查SSL证书是否存在: `ls -la /home/ubuntu/txquant/ssl/live/txquant.xyz/`
2. 检查证书有效期: `docker run --rm -v /home/ubuntu/txquant/ssl:/etc/letsencrypt certbot/certbot certificates`
3. 手动续期证书: `bash /home/ubuntu/txquant/renew-ssl.sh`
4. 重启Nginx: `docker restart txquant-nginx`

### 证书续期失败
1. 检查域名解析是否正常
2. 检查80和443端口是否开放
3. 查看续期日志: `cat /var/log/ssl-renewal.log`
4. 手动测试续期: `bash /home/ubuntu/txquant/renew-ssl.sh`

### API请求失败
1. 检查后端容器状态: `docker ps | grep txquant-api`
2. 查看后端日志: `docker logs txquant-api`
3. 测试健康检查: `curl http://localhost:8080/health`

## 技术支持

如遇到问题，请检查：
1. Docker服务是否正常运行
2. 网络连接是否正常
3. 端口是否被占用
4. 容器日志中的错误信息

---

**部署完成时间**: 2026-03-17
**部署版本**: v0.1.0
**域名**: txquant.xyz
**HTTPS状态**: ✅ 已启用
**SSL证书**: Let's Encrypt (有效期至 2026-06-14)
