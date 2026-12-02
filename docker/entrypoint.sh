#!/usr/bin/env bash
set -euo pipefail

UVICORN_WORKERS="${UVICORN_WORKERS:-1}"

uvicorn backend.APIs.app:app \
    --host 127.0.0.1 \
    --port 8000 \
    --workers "${UVICORN_WORKERS}" \
    --proxy-headers \
    --forwarded-allow-ips='*' &
UVICORN_PID=$!

nginx -g 'daemon off;' &
NGINX_PID=$!

cleanup() {
    kill -TERM "${NGINX_PID}" "${UVICORN_PID}" 2>/dev/null || true
    wait "${NGINX_PID}" "${UVICORN_PID}" 2>/dev/null || true
}

trap cleanup INT TERM

set +e
wait -n "${UVICORN_PID}" "${NGINX_PID}"
EXIT_CODE=$?
set -e

cleanup
exit "${EXIT_CODE}"
