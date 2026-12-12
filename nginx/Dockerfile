# syntax=docker/dockerfile:1.7
FROM nginx:1.28.0-alpine3.21-slim

COPY nginx.conf /etc/nginx/nginx.conf

# Nginx non-root çalıştığı için tüm geçici dizinleri önceden oluşturup
# 10001:10001 sahipliğine ver. Çalışma anında /tmp bir tmpfs ile
# gölgelenirse Nginx bunları kendisi (10001 olarak) yeniden oluşturur.
RUN mkdir -p \
        /tmp/nginx-client-body \
        /tmp/nginx-proxy \
        /tmp/nginx-fastcgi \
        /tmp/nginx-uwsgi \
        /tmp/nginx-scgi \
 && chown -R 10001:10001 \
        /tmp/nginx-client-body \
        /tmp/nginx-proxy \
        /tmp/nginx-fastcgi \
        /tmp/nginx-uwsgi \
        /tmp/nginx-scgi

USER 10001:10001
EXPOSE 8080
