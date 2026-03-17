#!/bin/bash

# 检查当前分支
git branch

# 切换到dev分支
git checkout dev

# 添加修改的文件
git add frontend/package.json

git add backend/requirements.txt

git add backend/app/core/cache.py

git add backend/app/main.py

git add backend/app/api/strategies.py

git add backend/app/api/account.py

git add backend/tests/test_auth_register.py

# 提交更改
git commit -m "修复环境问题：
1. 前端：降级vitest版本到3.0.0，解决与Node.js v20.11.0的兼容性问题
2. 后端：使用redis库替代aioredis，解决TimeoutError冲突问题
3. 移除所有对cache方法的await关键字，使用同步接口
4. 修复测试用例，确保测试通过"

# 推送更改到dev分支
git push origin dev

# 显示状态
git status
