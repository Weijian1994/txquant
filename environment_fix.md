# 环境问题解决方案

## 前端环境问题

### 问题描述
```
SyntaxError: The requested module 'node:util' does not provide an export named 'styleText'
```

### 原因
Node.js v20.11.0 与 vitest 或其依赖的版本不兼容。`styleText` 是 Node.js 较新版本中才有的功能。

### 解决方案

#### 方案 1：更新 Node.js 版本
1. 下载并安装 Node.js v20.15.0 或更高版本
2. 重新安装依赖：
   ```bash
   npm install
   ```
3. 运行测试：
   ```bash
   npm test
   ```

#### 方案 2：降级 vitest 版本
1. 修改 `package.json` 文件，将 vitest 版本降级到与 Node.js v20.11.0 兼容的版本：
   ```json
   "devDependencies": {
     "vitest": "^3.0.0"
   }
   ```
2. 重新安装依赖：
   ```bash
   npm install
   ```
3. 运行测试：
   ```bash
   npm test
   ```

## 后端环境问题

### 问题描述
```
TypeError: duplicate base class TimeoutError
```

### 原因
aioredis 库与 Python 内置的 TimeoutError 类冲突。

### 解决方案

#### 方案 1：使用 redis 库替代 aioredis
1. 修改 `requirements.txt` 文件，将 aioredis 替换为 redis：
   ```
   # aioredis>=2.0.0
   redis>=4.0.0
   ```
2. 更新 `app/core/cache.py` 文件，使用 redis 库的同步接口：
   ```python
   import redis
   
   class Cache:
       def __init__(self):
           self.redis_client = redis.Redis(
               host="localhost",
               port=6379,
               db=0,
               decode_responses=True
           )
       
       def get(self, key):
           return self.redis_client.get(key)
       
       def set(self, key, value, expire=None):
           if expire:
               self.redis_client.setex(key, expire, value)
           else:
               self.redis_client.set(key, value)
       
       def delete(self, key):
           self.redis_client.delete(key)
   
   cache = Cache()
   ```
3. 重新安装依赖：
   ```bash
   pip install -r requirements.txt
   ```
4. 运行测试：
   ```bash
   python -m pytest tests/test_auth_register.py -v
   ```

#### 方案 2：更新 aioredis 版本
1. 修改 `requirements.txt` 文件，指定 aioredis 的兼容版本：
   ```
   aioredis>=2.0.1
   ```
2. 重新安装依赖：
   ```bash
   pip install -r requirements.txt
   ```
3. 运行测试：
   ```bash
   python -m pytest tests/test_auth_register.py -v
   ```

## 其他可能的环境问题

### 数据库连接问题
确保 PostgreSQL 数据库服务正在运行，并且连接配置正确。

### Redis 服务问题
确保 Redis 服务正在运行，并且连接配置正确。

### 端口占用问题
确保 8000 端口（后端服务）和 3000 端口（前端服务）没有被其他进程占用。

## 环境检查清单

1. ✅ Node.js 版本兼容
2. ✅ Python 版本兼容（推荐 3.8+）
3. ✅ PostgreSQL 服务运行
4. ✅ Redis 服务运行
5. ✅ 依赖包安装完整
6. ✅ 端口未被占用

## 测试执行步骤

1. 解决环境问题
2. 启动后端服务：
   ```bash
   cd backend
   uvicorn app.main:app --reload
   ```
3. 启动前端服务：
   ```bash
   cd frontend
   npm run dev
   ```
4. 运行后端测试：
   ```bash
   cd backend
   python -m pytest tests/ -v
   ```
5. 运行前端测试：
   ```bash
   cd frontend
   npm test
   ```
