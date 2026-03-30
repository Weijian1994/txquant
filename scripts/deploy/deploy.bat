@echo off

REM 天行量化系统部署脚本（Windows版本）
REM 使用前请先配置环境变量文件 .env

echo 开始部署天行量化系统...

REM 检查环境变量文件
if exist "%~dp0..\..\deploy\.env" (
    echo 加载环境变量...
    for /f "tokens=1* delims==" %%a in ('type "%~dp0..\..\deploy\.env" ^| findstr /v "^#"') do set "%%a=%%b"
) else (
    echo 警告: 未找到 .env 文件，将使用默认配置
    echo 建议: 复制 deploy/.env.example 为 deploy/.env 并修改配置
)

REM 设置默认值（生产环境必须修改）
if not defined JWT_SECRET_KEY set JWT_SECRET_KEY=%RANDOM%%RANDOM%%RANDOM%%RANDOM%
if not defined INITIAL_USERNAME set INITIAL_USERNAME=admin
if not defined INITIAL_PASSWORD set INITIAL_PASSWORD=%RANDOM%%RANDOM%%RANDOM%%RANDOM%

REM 创建数据目录
mkdir "%~dp0..\..\data\uploads" 2>nul

REM 构建后端镜像
echo 构建后端镜像...
cd "%~dp0..\..\backend"
docker build -t txquant-backend .

REM 构建前端镜像
echo 构建前端镜像...
cd "%~dp0..\..\frontend"
docker build -t txquant-frontend .

REM 停止并删除旧容器
echo 停止旧容器...
docker stop txquant-api txquant-frontend txquant-nginx 2>nul || true
docker rm txquant-api txquant-frontend txquant-nginx 2>nul || true

REM 创建网络
echo 创建Docker网络...
docker network create txquant-network 2>nul || true

REM 启动后端容器
echo 启动后端容器...
docker run -d ^
  --name txquant-api ^
  --network txquant-network ^
  --restart unless-stopped ^
  -v txquant-data:/app/data ^
  -e DATABASE_URL="sqlite:///./data/txquant.db" ^
  -e UPLOAD_DIR="/app/data/uploads" ^
  -e JWT_SECRET_KEY="%JWT_SECRET_KEY%" ^
  -e INITIAL_USERNAME="%INITIAL_USERNAME%" ^
  -e INITIAL_PASSWORD="%INITIAL_PASSWORD%" ^
  -e LOGIN_RATE_LIMIT_ENABLED="%LOGIN_RATE_LIMIT_ENABLED:-false%" ^
  txquant-backend

REM 启动前端容器
echo 启动前端容器...
docker run -d ^
  --name txquant-frontend ^
  --network txquant-network ^
  --restart unless-stopped ^
  txquant-frontend

REM 启动Nginx容器
echo 启动Nginx容器...
docker run -d ^
  --name txquant-nginx ^
  --network txquant-network ^
  --restart unless-stopped ^
  -p 80:80 ^
  -p 443:443 ^
  -v "%~dp0..\..\deploy\nginx.conf:/etc/nginx/conf.d/default.conf:ro" ^
  nginx:alpine

echo.
echo ==========================================
echo 部署完成！
echo ==========================================
echo 访问地址: http://localhost
echo 用户名: %INITIAL_USERNAME%
echo 密码: %INITIAL_PASSWORD%
echo.
echo ⚠️  安全提示:
echo 1. 请立即使用上述凭据登录并修改密码
echo 2. 建议将 JWT_SECRET_KEY 保存到安全的地方
echo 3. 生产环境请务必使用强密码
echo ==========================================

pause
