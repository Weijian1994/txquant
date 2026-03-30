@echo off

REM 回滚脚本：用于在出现问题时快速回滚系统

REM 配置
set BACKUP_DIR=./backups
set DB_BACKUP_FILE=txquant_backup.db
set CODE_BACKUP_DIR=code_backup

echo === 系统回滚脚本 ===

REM 检查备份文件是否存在
if not exist "%BACKUP_DIR%\%DB_BACKUP_FILE%" (
    echo 错误: 数据库备份文件不存在!
    echo 请先运行数据库备份: sqlite3 txquant.db ".backup %BACKUP_DIR%\%DB_BACKUP_FILE%"
    pause
    exit /b 1
)

if not exist "%BACKUP_DIR%\%CODE_BACKUP_DIR%" (
    echo 错误: 代码备份目录不存在!
    echo 请先运行代码备份: xcopy /E /I app %BACKUP_DIR%\%CODE_BACKUP_DIR%
    pause
    exit /b 1
)

REM 停止服务
echo 正在停止服务...
taskkill /F /IM "python.exe" /FI "WINDOWTITLE eq *uvicorn*" 2>nul
timeout /t 3 /nobreak >nul

REM 回滚数据库
echo 正在回滚数据库...
if exist "txquant.db" (
    set "TIMESTAMP=%date:~0,4%%date:~5,2%%date:~8,2%_%time:~0,2%%time:~3,2%%time:~6,2%"
    set "TIMESTAMP=%TIMESTAMP: =0%"
    copy "txquant.db" "txquant.db.%TIMESTAMP%"
    echo 已备份当前数据库
)

copy "%BACKUP_DIR%\%DB_BACKUP_FILE%" "txquant.db"
if %errorlevel% equ 0 (
    echo 数据库回滚成功!
) else (
    echo 数据库回滚失败!
    pause
    exit /b 1
)

REM 回滚代码
echo 正在回滚代码...
if exist "app" (
    set "TIMESTAMP=%date:~0,4%%date:~5,2%%date:~8,2%_%time:~0,2%%time:~3,2%%time:~6,2%"
    set "TIMESTAMP=%TIMESTAMP: =0%"
    xcopy /E /I /Y "app" "app.%TIMESTAMP%"
    echo 已备份当前代码
)

rd /s /q "app" 2>nul
xcopy /E /I /Y "%BACKUP_DIR%\%CODE_BACKUP_DIR%" "app"
if %errorlevel% equ 0 (
    echo 代码回滚成功!
) else (
    echo 代码回滚失败!
    pause
    exit /b 1
)

REM 重启服务
echo 正在重启服务...
start "uvicorn" python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
timeout /t 5 /nobreak >nul

REM 检查服务状态
echo 正在检查服务状态...
ping localhost -n 1 >nul
if %errorlevel% equ 0 (
    echo 服务重启成功!
) else (
    echo 服务重启失败!
    pause
    exit /b 1
)

echo === 回滚完成 ===
pause
