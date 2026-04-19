@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul

REM 获取项目根目录
set "SCRIPT_DIR=%~dp0"
cd /d "%SCRIPT_DIR%..\.."
set "PROJECT_ROOT=%CD%"

powershell -NoProfile -Command "Write-Host '========================================' -ForegroundColor Cyan"
powershell -NoProfile -Command "Write-Host '天行量化系统 启动脚本' -ForegroundColor Cyan"
powershell -NoProfile -Command "Write-Host '========================================' -ForegroundColor Cyan"
echo 当前目录: "%PROJECT_ROOT%"

REM 1. 检查 Redis
powershell -NoProfile -Command "Write-Host '[1/4] 检查 Redis 服务...' -ForegroundColor Yellow"
if exist "redis\redis-cli.exe" (
    "redis\redis-cli.exe" ping >nul 2>&1
    if errorlevel 1 (
        if exist "redis\redis-server.exe" (
            powershell -NoProfile -Command "Write-Host '    - Redis 未运行，正在启动...' -ForegroundColor Gray"
            start "天行量化-Redis" /min "redis\redis-server.exe"
            timeout /t 3 >nul
        ) else (
            powershell -NoProfile -Command "Write-Host '    - Redis 可执行文件不存在，将使用内存缓存...' -ForegroundColor Magenta"
        )
    ) else (
        powershell -NoProfile -Command "Write-Host '    - OK: Redis 正在运行。' -ForegroundColor Green"
    )
) else (
    powershell -NoProfile -Command "Write-Host '    - Redis 命令行工具不存在，将使用内存缓存...' -ForegroundColor Magenta"
)

REM 2. 检查配置文件
powershell -NoProfile -Command "Write-Host '[2/4] 检查配置文件...' -ForegroundColor Yellow"
if not exist "backend\.env" (
    if exist "backend\.env.example" (
        powershell -NoProfile -Command "Write-Host '    - 正在从模板创建 .env 文件...' -ForegroundColor Gray"
        copy "backend\.env.example" "backend\.env" >nul
    ) else (
        powershell -NoProfile -Command "Write-Host '[错误] 找不到 .env.example 文件，无法创建配置。' -ForegroundColor Red"
        pause
        exit /b 1
    )
)
powershell -NoProfile -Command "Write-Host '    - OK: 配置文件已就绪。' -ForegroundColor Green"

REM 3. 检查环境与依赖
powershell -NoProfile -Command "Write-Host '[3/4] 检查运行环境...' -ForegroundColor Yellow"
set "VENV_PYTHON=%PROJECT_ROOT%\.venv\Scripts\python.exe"
if not exist "%VENV_PYTHON%" (
    powershell -NoProfile -Command "Write-Host '    - [警告] 未找到虚拟环境 .venv，将使用系统 Python。' -ForegroundColor Magenta"
    set "VENV_PYTHON=python"
) else (
    powershell -NoProfile -Command "Write-Host '    - OK: 使用虚拟环境 Python。' -ForegroundColor Green"
)

REM 4. 启动服务
powershell -NoProfile -Command "Write-Host '[4/4] 启动核心服务...' -ForegroundColor Yellow"

REM 启动后端 API
powershell -NoProfile -Command "Write-Host '    - 正在启动后端 API (端口 8000)...' -ForegroundColor Gray"
cd /d "%PROJECT_ROOT%\backend"
start "天行量化-后端API" "%VENV_PYTHON%" -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1

REM 启动策略引擎
powershell -NoProfile -Command "Write-Host '    - 正在检查并启动策略引擎...' -ForegroundColor Gray"
set "PYTHONPATH=%PROJECT_ROOT%\backend;%PROJECT_ROOT%"
powershell -NoProfile -Command ^
    "$proc = Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*engine.runner*' }; ^
    if (-not $proc) { ^
        Start-Process -FilePath '%VENV_PYTHON%' -ArgumentList '-m engine.runner' -WorkingDirectory '%PROJECT_ROOT%\backend' -WindowStyle Normal; ^
        Write-Host '      - 策略引擎已拉起。' -ForegroundColor Green; ^
    } else { ^
        Write-Host '      - 策略引擎已在运行中。' -ForegroundColor Green; ^
    }"

powershell -NoProfile -Command "Write-Host '========================================' -ForegroundColor Cyan"
powershell -NoProfile -Command "Write-Host '系统启动成功！' -ForegroundColor Cyan"
echo 后端地址: http://localhost:8000
echo 日志文件: backend/logs/txquant.log
powershell -NoProfile -Command "Write-Host '========================================' -ForegroundColor Cyan"
powershell -NoProfile -Command "Write-Host '请务必在 backend/.env 中配置正确的 TQSDK 账号，否则策略无法开仓。' -ForegroundColor Magenta"
powershell -NoProfile -Command "Write-Host '本窗口可随时关闭。' -ForegroundColor Gray"
pause
