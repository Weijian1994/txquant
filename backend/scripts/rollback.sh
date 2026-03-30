#!/bin/bash

# 回滚脚本：用于在出现问题时快速回滚系统

# 配置
BACKUP_DIR="./backups"
DB_BACKUP_FILE="txquant_backup.db"
CODE_BACKUP_DIR="code_backup"

# 颜色定义
GREEN="\033[0;32m"
YELLOW="\033[1;33m"
RED="\033[0;31m"
NC="\033[0m" # No Color

echo -e "${GREEN}=== 系统回滚脚本 ===${NC}"

# 检查备份文件是否存在
if [ ! -f "$BACKUP_DIR/$DB_BACKUP_FILE" ]; then
    echo -e "${RED}错误: 数据库备份文件不存在!${NC}"
    echo -e "${YELLOW}请先运行数据库备份: sqlite3 txquant.db \".backup $BACKUP_DIR/$DB_BACKUP_FILE\"${NC}"
    exit 1
fi

if [ ! -d "$BACKUP_DIR/$CODE_BACKUP_DIR" ]; then
    echo -e "${RED}错误: 代码备份目录不存在!${NC}"
    echo -e "${YELLOW}请先运行代码备份: cp -r app $BACKUP_DIR/$CODE_BACKUP_DIR${NC}"
    exit 1
fi

# 停止服务
echo -e "${YELLOW}正在停止服务...${NC}
if command -v pkill &> /dev/null; then
    pkill -f "uvicorn"
else
    # Windows 环境
    taskkill /F /IM "python.exe" /FI "WINDOWTITLE eq *uvicorn*"
fi
sleep 3

# 回滚数据库
echo -e "${YELLOW}正在回滚数据库...${NC}"
if [ -f "txquant.db" ]; then
    cp txquant.db "txquant.db.$(date +%Y%m%d_%H%M%S)"
    echo -e "${GREEN}已备份当前数据库${NC}"
fi

cp "$BACKUP_DIR/$DB_BACKUP_FILE" txquant.db
if [ $? -eq 0 ]; then
    echo -e "${GREEN}数据库回滚成功!${NC}"
else
    echo -e "${RED}数据库回滚失败!${NC}"
    exit 1
fi

# 回滚代码
echo -e "${YELLOW}正在回滚代码...${NC}"
if [ -d "app" ]; then
    cp -r app "app.$(date +%Y%m%d_%H%M%S)"
    echo -e "${GREEN}已备份当前代码${NC}"
fi

rm -rf app
cp -r "$BACKUP_DIR/$CODE_BACKUP_DIR" app
if [ $? -eq 0 ]; then
    echo -e "${GREEN}代码回滚成功!${NC}"
else
    echo -e "${RED}代码回滚失败!${NC}"
    exit 1
fi

# 重启服务
echo -e "${YELLOW}正在重启服务...${NC}"
if command -v nohup &> /dev/null; then
    nohup uvicorn app.main:app --host 0.0.0.0 --port 8000 > server.log 2>&1 &
else
    # Windows 环境
    start "uvicorn" python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
fi
sleep 5

# 检查服务状态
echo -e "${YELLOW}正在检查服务状态...${NC}"
if command -v curl &> /dev/null; then
    curl -s http://localhost:8000/health
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}服务重启成功!${NC}"
    else
        echo -e "${RED}服务重启失败!${NC}"
        exit 1
    fi
else
    echo -e "${YELLOW}无法检查服务状态，请手动验证${NC}"
fi

echo -e "${GREEN}=== 回滚完成 ===${NC}"
