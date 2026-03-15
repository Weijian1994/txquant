# 天行量化 · 前端

Vue 3 + Vite + TypeScript + Vant 4，移动端 H5。

## 开发

```bash
npm install
npm run dev
```

默认代理 `/api`、`/health` 到 `http://127.0.0.1:8000`，需先启动后端。

**后端用 Docker（Nginx 在 80 端口）时**：在 frontend 目录新建 `.env`，写一行 `VITE_PROXY_TARGET=http://127.0.0.1:80`，然后重新执行 `npm run dev`，否则登录请求会发到 8000 导致连不上或仍被限流。

## 自测

**自动化**：`npm run test` 运行 Vitest 单元/组件测试（登录 store、auth API、LoginView、路由守卫）。

**手工冒烟**（需后端已启动）：
1. 打开 http://localhost:5173/login，输入 alex/123456，点击登录，应跳转首页
2. 未登录直接访问 /home，应跳转 /login
3. 登录后访问 /login，应跳转 /home
4. 构建：`npm run build` 无报错，`npm run preview` 可预览

后端自测见 [backend/README](../backend/README.md)。

## 构建

```bash
npm run build
```

产物在 `dist/`。

## 路由

- `/login` 登录
- `/home` 首页
- `/config` 品种配置
- `/profile` 我的
- `/account-binding` 账户绑定
- `/backtest` 回测

未登录访问需鉴权页会跳转登录；登录后访问 `/login` 会跳转首页。
