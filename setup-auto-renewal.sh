#!/bin/bash

# 设置SSL证书自动续期
# 每月1号凌晨3点自动续期证书

echo "设置SSL证书自动续期..."

# 添加crontab任务
(crontab -l 2>/dev/null | grep -v "renew-ssl.sh"; echo "0 3 1 * * /home/ubuntu/txquant/renew-ssl.sh >> /var/log/ssl-renewal.log 2>&1") | crontab -

echo "✅ SSL证书自动续期已配置"
echo "续期时间: 每月1号凌晨3点"
echo "续期脚本: /home/ubuntu/txquant/renew-ssl.sh"
echo "日志文件: /var/log/ssl-renewal.log"
echo ""
echo "查看crontab任务: crontab -l"
echo "手动测试续期: bash /home/ubuntu/txquant/renew-ssl.sh"
