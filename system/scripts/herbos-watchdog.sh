#!/usr/bin/env bash
set -euo pipefail

BACKEND_URL="http://127.0.0.1:8765/api/health"
backend_failures=0
MAX_CHROMIUM_RSS_KB=$((2200 * 1024))
AUTH_LOG="/var/lib/herbos/auth-diagnostics.log"

log() {
    echo "[$(date -u +"%Y-%m-%dT%H:%M:%SZ")] [HerbOS-WATCHDOG] $*"
}

check_backend() {
    if curl -sf --max-time 3 "${BACKEND_URL}" >/dev/null 2>&1; then
        backend_failures=0
        return 0
    fi
    backend_failures=$((backend_failures + 1))
    log "WARN: Backend health check failed (${backend_failures}/3)"
    if (( backend_failures >= 3 )); then
        log "Backend still unresponsive, requesting systemd restart"
        systemctl restart herbos-backend.service 2>/dev/null || true
        backend_failures=0
    fi
}

check_runaway_chromium() {
    while read -r pid rss comm; do
        if [ -n "${pid}" ] && [ "${rss}" -gt "${MAX_CHROMIUM_RSS_KB}" ]; then
            local msg="Runaway Chromium PID=${pid} RSS=${rss}KB exceeded 2.2GB cap; invoking graceful SIGINT flush (profile preserved)"
            log "WARN: ${msg}"
            printf "[%s] [WATCHDOG] %s\n" "$(date -u +"%Y-%m-%dT%H:%M:%SZ")" "${msg}" >> "${AUTH_LOG}" 2>/dev/null || true
            if [ -x /usr/local/sbin/herbos-graceful-browser-stop ]; then
                /usr/local/sbin/herbos-graceful-browser-stop --all "WATCHDOG_RSS" 2>/dev/null || true
            else
                kill -INT "${pid}" 2>/dev/null || true
            fi
        fi
    done < <(ps -eo pid=,rss=,comm= | awk '$3 ~ /chromium|brave/ {print $1, $2, $3}')
}

check_network() {
    if command -v nmcli >/dev/null 2>&1; then
        local state
        state=$(nmcli -t -f STATE general 2>/dev/null || echo "connected")
        if [[ "${state}" == *"disconnected"* ]]; then
            log "WARN: Network disconnected; joining a saved Ethernet or Wi-Fi network..."
            nmcli networking on 2>/dev/null || true
            if [ -f /opt/herbos/system/app-adapter/herbos_wifi.py ]; then
                python3 /opt/herbos/system/app-adapter/herbos_wifi.py --reconnect >/dev/null 2>&1 || true
            fi
        fi
    fi
}

if [ "${1:-}" = "--once" ]; then
    check_backend
    check_runaway_chromium
    check_network
    exit 0
fi

log "HerbOS Watchdog service started."
while true; do
    check_backend
    check_runaway_chromium
    check_network
    sleep 5
done
