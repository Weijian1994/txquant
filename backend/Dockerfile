FROM mirror.ccs.tencentyun.com/library/python:3.11-slim

WORKDIR /app

# 复制必要的目录
COPY backend/ ./
COPY strategy/ ./strategy/

# 安装依赖
RUN apt-get update && apt-get install -y --no-install-recommends dmidecode && rm -rf /var/lib/apt/lists/*
RUN pip config set global.index-url https://mirrors.cloud.tencent.com/pypi/simple && \
    pip install --no-cache-dir -r requirements.txt

EXPOSE 8000

# 运行后端服务
CMD ["python", "-m", "app.main"]
