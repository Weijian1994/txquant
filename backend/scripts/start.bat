@echo off
REM 天行量化交易系统 - Windows 启动脚本

echo ========================================
echo 天行量化交易系统启动脚本
echo ========================================

REM 检查 Redis 是否运行
echo 检查 Redis 服务...
redis-cli ping >nul 2>&1
if errorlevel 1 (
    echo [警告] Redis 未运行，尝试启动...
    start "" redis-server ..\redis\redis.windows.conf
    timeout /t 3 >nul
)

REM 检查环境变量文件
if not exist .env (
    echo [错误] .env 文件不存在，请复制 .env.example 并配置
    exit /b 1
)

REM 启动后端服务
echo 启动后端服务...
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1

pause
