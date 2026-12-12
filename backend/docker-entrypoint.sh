#!/bin/sh
# Migration'ları tekrar çalıştırılabilir biçimde uygular, sonra API'yi başlatır.
# Veritabanını asla oluşturmaz/sıfırlamaz; yalnızca Alembic yönetir.
set -eu

DB_DIR="${AUTOCARE_DATABASE_DIR:-/data}"

if [ ! -d "$DB_DIR" ]; then
  echo "HATA: veritabanı dizini yok: $DB_DIR" >&2
  exit 1
fi
if [ ! -w "$DB_DIR" ]; then
  echo "HATA: veritabanı dizini yazılabilir değil: $DB_DIR (volume izinlerini kontrol edin)" >&2
  exit 1
fi

echo "Alembic migration durumu kontrol ediliyor..."
alembic upgrade head

# Rate limit sayaçları süreç içinde tutulduğu için tek worker kullanılır.
# --no-proxy-headers: X-Forwarded-For yalnızca uygulama tarafından,
# TRUSTED_PROXY_HOSTS allowlist'i ile okunur.
exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port 8000 \
  --no-proxy-headers \
  --workers 1
