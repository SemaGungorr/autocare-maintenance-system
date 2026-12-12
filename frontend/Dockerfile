# syntax=docker/dockerfile:1.7
FROM node:22.13.1-alpine3.21 AS build

WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY tsconfig.json postcss.config.js tailwind.config.js vite.config.ts index.html ./
COPY src ./src
RUN npm run build

# Production imajına yalnızca statik çıktı ve nginx girer; Node/toolchain kalmaz.
FROM nginx:1.28.0-alpine3.21-slim

COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/nginx.conf

# Nginx non-root çalıştığı için tüm geçici dizinleri önceden oluşturup
# 10001:10001 sahipliğine ver. Aksi halde varsayılan /var/cache/nginx
# yolları oluşturulmaya çalışılır ve "Permission denied" alınır.
RUN mkdir -p \
        /tmp/nginx-client-body \
        /tmp/nginx-proxy \
        /tmp/nginx-fastcgi \
        /tmp/nginx-uwsgi \
        /tmp/nginx-scgi \
 && chown -R 10001:10001 \
        /usr/share/nginx/html \
        /tmp/nginx-client-body \
        /tmp/nginx-proxy \
        /tmp/nginx-fastcgi \
        /tmp/nginx-uwsgi \
        /tmp/nginx-scgi \
 && chmod -R a+rX /usr/share/nginx/html

USER 10001:10001
EXPOSE 8080
