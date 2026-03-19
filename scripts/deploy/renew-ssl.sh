#!/bin/bash

# SSL证书自动续期脚本
# 建议添加到crontab中，每月执行一次

echo "开始续期SSL证书..."

# 续期证书
docker run --rm \
  -v /home/ubuntu/txquant/ssl:/etc/letsencrypt \
  -p 80:80 \
  certbot/certbot renew --quiet

if [ $? -eq 0 ]; then
    echo "证书续期成功！"
    echo "重启Nginx以应用新证书..."
    docker restart txquant-nginx
    echo "Nginx已重启"
else
    echo "证书续期失败或无需续期"
fi
