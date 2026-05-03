FROM mirror.ccs.tencentyun.com/library/node:18-alpine AS build

WORKDIR /app

# 使用国内镜像源加速npm包下载
RUN npm config set registry https://registry.npmmirror.com

COPY . /app

RUN npm install
ARG RUN_TESTS=false
RUN if [ "$RUN_TESTS" = "true" ]; then npm test; fi
RUN npm run build

FROM nginx:alpine

# 复制构建后的静态文件
COPY --from=build /app/dist /usr/share/nginx/html

# 复制nginx配置文件
COPY nginx.conf /etc/nginx/conf.d/default.conf

# 确保nginx配置文件权限正确
RUN chmod 644 /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
