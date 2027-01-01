#!/usr/bin/env bash
set -euo pipefail

# Ensure session runs as the default non-root Linux TV user "herbos"
if [ "$(id -u)" -eq 0 ] && id herbos >/dev/null 2>&1; then
    exec su -l herbos -c "/opt/herbos/system/wayland/herbos-session.sh"
fi

# Run Debian boot/install menu as root only on Live media (before /etc/herbos/.installed exists)
if [ -x /usr/local/sbin/herbos-debian-installer ] && [ ! -f /etc/herbos/.installed ] && [ ! -f /tmp/.herbos-installer-done ]; then
    sudo -n /usr/local/sbin/herbos-debian-installer || true
    touch /tmp/.herbos-installer-done
fi

LOG_FILE="/tmp/herbos-session.log"
exec > >(tee -a "${LOG_FILE}" 2>/dev/null) 2>&1
echo "[HerbOS-SESSION] Starting HerbOS Wayland Session as user=$(id -un) uid=$(id -u) HOME=${HOME}..."

for mod in drm drm_kms_helper virtio_gpu bochs usbhid hid_generic evdev uinput xpad joydev; do
    sudo -n /sbin/modprobe "$mod" 2>/dev/null || true
done
if [ -f /opt/herbos/system/input-manager/herbos_xbox360_mapper.py ]; then
    if ! sudo -n /bin/systemctl start herbos-xbox360.service 2>/dev/null; then
        sudo -n /usr/bin/python3 /opt/herbos/system/input-manager/herbos_xbox360_mapper.py \
            >>/tmp/herbos-xbox360.log 2>&1 &
    fi
fi

export XDG_SESSION_TYPE=wayland
export XDG_CURRENT_DESKTOP=HerbOS
export MOZ_ENABLE_WAYLAND=1
export QT_QPA_PLATFORM=wayland
export GDK_BACKEND=wayland
export WLR_NO_HARDWARE_CURSORS=1
export WLR_RENDERER_ALLOW_SOFTWARE=1

if [ -z "${XDG_RUNTIME_DIR:-}" ] || [ ! -w "${XDG_RUNTIME_DIR}" ]; then
    export XDG_RUNTIME_DIR="/tmp/herbos-runtime-$(id -u)"
    mkdir -p "${XDG_RUNTIME_DIR}"
    chmod 700 "${XDG_RUNTIME_DIR}"
fi

if command -v pipewire >/dev/null 2>&1 && ! pgrep -u "$(id -u)" -x pipewire >/dev/null 2>&1; then
    pipewire >/dev/null 2>&1 &
    sleep 0.3
    pipewire-pulse >/dev/null 2>&1 &
    wireplumber >/dev/null 2>&1 &
fi

for i in $(seq 1 40); do
    if curl -sf --max-time 3 http://127.0.0.1:8765/api/health >/dev/null 2>&1; then
        echo "[HerbOS-SESSION] herbos-backend is READY on http://127.0.0.1:8765"
        break
    fi
    sleep 0.5
done

# Ensure NetworkManager brings up Ethernet/Wi-Fi cleanly and log live network state
if command -v nmcli >/dev/null 2>&1; then
    sudo -n nmcli networking on 2>/dev/null || true
    sudo -n nmcli radio wifi on 2>/dev/null || true
    for dev in $(nmcli -t -f DEVICE,TYPE,STATE dev 2>/dev/null | awk -F: '$2=="ethernet" && ($3=="disconnected" || $3=="unavailable"){print $1}'); do
        sudo -n nmcli dev connect "$dev" >/dev/null 2>&1 || true
    done
    if [ -f /opt/herbos/system/app-adapter/herbos_wifi.py ]; then
        sudo -n /usr/bin/python3 /opt/herbos/system/app-adapter/herbos_wifi.py --reconnect >/dev/null 2>&1 || true
    fi
fi
if command -v tailscale >/dev/null 2>&1; then
    sudo -n systemctl start tailscaled.service >/dev/null 2>&1 || true
fi
if [ -f /opt/herbos/system/app-adapter/herbos_location.py ]; then
    sudo -n /usr/bin/python3 /opt/herbos/system/app-adapter/herbos_location.py --sync \
        >/tmp/herbos-location.log 2>&1 || true
fi
# ISO images stay Widevine-free. Download the CDM after the TV is online and
# turn Chromium protected playback on before streaming apps start.
if [ -f /opt/herbos/system/app-adapter/herbos_widevine.py ]; then
    sudo -n /usr/bin/python3 /opt/herbos/system/app-adapter/herbos_widevine.py --ensure \
        >/tmp/herbos-widevine.log 2>&1 &
fi
echo "[HerbOS-NET] user: $(id -un) HOME=${HOME} XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR}"
echo "[HerbOS-NET] ip: $(ip -br a 2>/dev/null | tr '\n' ';')"
echo "[HerbOS-NET] nmcli: $(nmcli -t -f DEVICE,TYPE,STATE,CONNECTION dev 2>/dev/null | tr '\n' ';')"
echo "[HerbOS-NET] resolv: $(grep nameserver /etc/resolv.conf 2>/dev/null | tr '\n' ';')"
sudo -n sh -c "cat ${LOG_FILE} > /dev/ttyS0" 2>/dev/null || true

sudo -n mkdir -p /run/herbos /run/herbos/locks /var/lib/herbos 2>/dev/null || true
sudo -n chown -R herbos:herbos /run/herbos 2>/dev/null || true
sudo -n touch /var/lib/herbos/auth-diagnostics.log /var/lib/herbos/auth-meta.json 2>/dev/null || true
sudo -n chmod 666 /var/lib/herbos/auth-diagnostics.log /var/lib/herbos/auth-meta.json 2>/dev/null || true
# A VM can drive HDMI through a passed-through GPU. Check the display and
# render node on the same PCI device before trying accelerated composition.
has_display_gpu() {
    local card node status driver
    for card in "$1"/card[0-9]*; do
        [[ ${card##*/} =~ ^card[0-9]+$ ]] || continue
        driver=$(readlink "$card/device/driver") || continue
        case "${driver##*/}" in i915|xe|amdgpu) ;; *) continue ;; esac
        for node in "$card"/device/drm/renderD*; do
            [[ -r "$2/${node##*/}" && -w "$2/${node##*/}" ]] || continue
            for status in "$card"-*/status; do
                if [[ -r "$status" ]] && grep -qx connected "$status"; then
                    return 0
                fi
            done
        done
    done
    return 1
}

quit_plymouth_when_compositor_ready() {
    sudo -n mkdir -p /run/herbos >/dev/null 2>&1 || mkdir -p /run/herbos >/dev/null 2>&1 || true
    (
        local i sock
        for i in $(seq 1 150); do
            for sock in "${XDG_RUNTIME_DIR}/wayland-0" "/run/user/$(id -u)/wayland-0"; do
                if [ -S "$sock" ]; then
                    sudo -n touch /run/herbos/compositor-ready >/dev/null 2>&1 || touch /run/herbos/compositor-ready >/dev/null 2>&1 || true
                    if command -v plymouth >/dev/null 2>&1 && plymouth --ping >/dev/null 2>&1; then
                        sudo -n plymouth quit --retain-splash >/dev/null 2>&1 || plymouth quit --retain-splash >/dev/null 2>&1 || true
                    fi
                    exit 0
                fi
            done
            sleep 0.2
        done
    ) >/dev/null 2>&1 &
    disown $! 2>/dev/null || true
}

LAUNCH_CMD="/usr/local/bin/herbos-app-supervisor"
echo "[HerbOS-SESSION] Starting Wayland Compositor with command: ${LAUNCH_CMD}"
quit_plymouth_when_compositor_ready
if [ -S /run/seatd.sock ] && [ -w /run/seatd.sock ]; then
    export LIBSEAT_BACKEND=seatd
fi
# Keep the distro compositor available if a TV lacks the overlay runtime.
COMPOSITOR=cage
if [[ -x /opt/herbos/system/wayland/herbos-cage ]] && /opt/herbos/system/wayland/herbos-cage -v >/dev/null 2>&1; then
    COMPOSITOR=/opt/herbos/system/wayland/herbos-cage
fi
# Mirror every connected display. Stock Cage only understands extend and last.
COMPOSITOR_ARGS=(-s)
if [[ "$COMPOSITOR" != cage ]]; then
    COMPOSITOR_ARGS+=(-m mirror)
fi
if systemd-detect-virt -q 2>/dev/null; then
    if has_display_gpu /sys/class/drm /dev/dri; then
        echo "[HerbOS-SESSION] Trying the attached GPU in this VM"
        if dbus-run-session -- "$COMPOSITOR" "${COMPOSITOR_ARGS[@]}" -- "$LAUNCH_CMD"; then
            exit 0
        fi
        echo "[HerbOS-SESSION] GPU session failed, retrying with software rendering"
    fi
    export WLR_RENDERER=pixman
    export LIBGL_ALWAYS_SOFTWARE=1
fi
if [[ "$COMPOSITOR" != cage ]]; then
    if dbus-run-session -- "$COMPOSITOR" "${COMPOSITOR_ARGS[@]}" -- "$LAUNCH_CMD"; then
        exit 0
    fi
    echo "[HerbOS-SESSION] Overlay compositor unavailable, starting the distro compositor"
fi
exec dbus-run-session -- cage -s -- "$LAUNCH_CMD"
