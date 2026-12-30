#!/bin/sh
set -eu

is_truthy() {
    value="$(printf '%s' "${1:-}" | tr '[:upper:]' '[:lower:]')"
    case "$value" in
        true|1|yes) return 0 ;;
        *) return 1 ;;
    esac
}

run_migrations() {
    max_attempts=3
    attempt=1
    delay=2

    while [ "$attempt" -le "$max_attempts" ]; do
        echo "Running database migrations (attempt ${attempt}/${max_attempts})..."
        if alembic upgrade head; then
            echo "Database migrations applied successfully."
            return 0
        fi

        if [ "$attempt" -eq "$max_attempts" ]; then
            echo "Database migrations failed after ${max_attempts} attempts." >&2
            return 1
        fi

        echo "Migration attempt ${attempt} failed. Retrying in ${delay}s..." >&2
        sleep "$delay"
        attempt=$((attempt + 1))
        delay=$((delay * 2))
    done
}

if is_truthy "${RUN_MIGRATIONS_ON_STARTUP:-true}"; then
    run_migrations
else
    echo "Skipping database migrations on startup (RUN_MIGRATIONS_ON_STARTUP=${RUN_MIGRATIONS_ON_STARTUP:-false})."
fi

set -- uvicorn app.main:create_app --factory \
    --host 0.0.0.0 \
    --port "${PORT:-8000}" \
    --workers "${UVICORN_WORKERS:-1}" \
    --timeout-keep-alive "${UVICORN_TIMEOUT_KEEP_ALIVE:-5}" \
    --ws-ping-interval "${UVICORN_WS_PING_INTERVAL:-20}" \
    --ws-ping-timeout "${UVICORN_WS_PING_TIMEOUT:-20}"

if is_truthy "${TRUST_PROXY_HEADERS:-false}"; then
    app_env="$(printf '%s' "${APP_ENV:-development}" | tr '[:upper:]' '[:lower:]')"
    forwarded_ips="${FORWARDED_ALLOW_IPS:-127.0.0.1}"
    if [ "$app_env" = "production" ] || [ "$app_env" = "staging" ]; then
        if [ -z "${FORWARDED_ALLOW_IPS:-}" ] || [ "$forwarded_ips" = "*" ]; then
            echo "FORWARDED_ALLOW_IPS must be set to explicit trusted proxy IP(s)/CIDR(s) when TRUST_PROXY_HEADERS=true in ${app_env}." >&2
            exit 1
        fi
    fi
    set -- "$@" --proxy-headers --forwarded-allow-ips "$forwarded_ips"
fi

exec "$@"
