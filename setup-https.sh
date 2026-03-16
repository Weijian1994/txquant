#!/bin/bash

# HTTPS配置脚本
# 使用前请设置环境变量: CERT_EMAIL, DOMAIN_NAME

# 从环境变量读取配置，使用默认值
CERT_EMAIL=${CERT_EMAIL:-"admin@example.com"}
DOMAIN_NAME=${DOMAIN_NAME:-"txquant.xyz"}

echo "开始配置域名 ${DOMAIN_NAME} 的HTTPS..."
echo "使用邮箱: ${CERT_EMAIL}"

# 创建证书目录
mkdir -p /home/ubuntu/txquant/certbot
mkdir -p /home/ubuntu/txquant/ssl

echo "1. 使用standalone模式获取SSL证书..."
docker run --rm \
  -v /home/ubuntu/txquant/ssl:/etc/letsencrypt \
  -p 80:80 \
  certbot/certbot certonly --standalone \
  --email "${CERT_EMAIL}" \
  --agree-tos \
  --no-eff-email \
  --force-renewal \
  -d "${DOMAIN_NAME}" \
  -d "www.${DOMAIN_NAME}"

if [ $? -eq 0 ]; then
    echo "2. SSL证书获取成功！"
    echo "3. 更新Nginx配置为HTTPS模式..."
    
    # 停止当前的nginx容器
    docker stop txquant-nginx
    docker rm txquant-nginx
    
    # 使用HTTPS配置启动nginx
    docker run -d \
      --name txquant-nginx \
      --network txquant-network \
      --restart unless-stopped \
      -p 80:80 \
      -p 443:443 \
      -v /home/ubuntu/txquant/deploy/nginx-https.conf:/etc/nginx/conf.d/default.conf:ro \
      -v /home/ubuntu/txquant/certbot:/var/www/certbot:ro \
      -v /home/ubuntu/txquant/ssl:/etc/nginx/ssl:ro \
      nginx:alpine
    
    echo "等待Nginx启动..."
    sleep 5
    
    echo "4. 测试HTTPS访问..."
    echo "测试HTTP重定向..."
    curl -I "http://${DOMAIN_NAME}" 2>/dev/null | grep -E "HTTP|Location"
    
    echo ""
    echo "测试HTTPS访问..."
    curl -I "https://${DOMAIN_NAME}" 2>/dev/null | grep -E "HTTP|Server"
    
    echo ""
    echo "✅ HTTPS配置完成！"
    echo "访问地址: https://${DOMAIN_NAME}"
    echo "证书位置: /home/ubuntu/txquant/ssl"
    echo "证书有效期: 90天"
else
    echo "❌ SSL证书获取失败，请检查："
    echo "1. 域名 ${DOMAIN_NAME} 是否正确解析到服务器IP"
    echo "2. 服务器防火墙是否开放80和443端口"
    echo "3. 网络连接是否正常"
    echo ""
    echo "使用说明:"
    echo "设置环境变量后重新运行:"
    echo "  export CERT_EMAIL=your-email@example.com"
    echo "  export DOMAIN_NAME=your-domain.com"
    echo "  bash setup-https.sh"
    exit 1
fi
