#!/bin/bash
# Docker清理脚本 - 每月执行一次
# 使用方式: 0 0 1 * * /home/ubuntu/txquant/scripts/docker_cleanup.sh

docker system prune -a -f
echo "Docker清理完成 - $(date)" >> /home/ubuntu/txquant/logs/docker_cleanup.log
