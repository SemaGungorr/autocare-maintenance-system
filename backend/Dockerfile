# syntax=docker/dockerfile:1.7
FROM python:3.12.8-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Yalnızca production bağımlılıkları; pytest/httpx imaja girmez.
COPY requirements.txt ./
RUN pip install --no-cache-dir --requirement requirements.txt

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

# Non-root çalışma; veri dizini volume tarafından da yazılabilir olmalı.
RUN groupadd --gid 10001 autocare \
 && useradd --uid 10001 --gid autocare --no-create-home --shell /usr/sbin/nologin autocare \
 && mkdir -p /data \
 && chown -R autocare:autocare /data /app \
 && chmod 0755 /usr/local/bin/docker-entrypoint.sh

USER 10001:10001

EXPOSE 8000

ENTRYPOINT ["docker-entrypoint.sh"]
