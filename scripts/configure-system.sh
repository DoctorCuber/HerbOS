#!/usr/bin/env bash
# ==============================================================================
# HerbOS — System Configuration & Staging Script (configure-system.sh)
# Stages systemd services, udev rules, Kodi keymaps, Wayland labwc/cage configs,
# Plymouth boot splash theme, and /etc/herbos configuration into a target rootfs
# (or /opt/herbos on the host in --stage-only mode).
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ISO_VERSION="$(cat "${ROOT_DIR}/system/configuration/version")"
TARGET_ROOT="${1:-${ROOT_DIR}/dist/staging-rootfs}"
LOG_DIR="${ROOT_DIR}/dist/logs"
mkdir -p "${LOG_DIR}"
LOG_FILE="${LOG_DIR}/configure-system.log"

log() {
    echo "[$(date -u +"%Y-%m-%dT%H:%M:%SZ")] [CONFIGURE-SYSTEM] $*" | tee -a "${LOG_FILE}"
}

main() {
    log "Configuring HerbOS system files into target root: ${TARGET_ROOT}"
    mkdir -p "${TARGET_ROOT}/opt/herbos" \
             "${TARGET_ROOT}/etc/herbos" \
             "${TARGET_ROOT}/etc/plymouth" \
             "${TARGET_ROOT}/etc/systemd/system/getty@tty1.service.d" \
             "${TARGET_ROOT}/etc/systemd/system/plymouth-quit.service.d" \
             "${TARGET_ROOT}/etc/udev/rules.d" \
             "${TARGET_ROOT}/usr/local/bin" \
             "${TARGET_ROOT}/usr/share/plymouth/themes/herbos" \
             "${TARGET_ROOT}/etc/skel/.kodi/userdata/keymaps" \
             "${TARGET_ROOT}/etc/skel/.config/labwc" \
             "${TARGET_ROOT}/etc/skel/Media/Movies" \
             "${TARGET_ROOT}/etc/skel/Media/Music" \
             "${TARGET_ROOT}/etc/calamares"

    # 1. Copy compiled launcher and system daemons
    # Stage only the compiled UI and runtime. Local provisioning packages,
    # source checkouts and Python caches must never leak into the image.
    mkdir -p "${TARGET_ROOT}/opt/herbos/launcher" "${TARGET_ROOT}/opt/herbos/system"
    cp -rf "${ROOT_DIR}/launcher/dist" "${TARGET_ROOT}/opt/herbos/launcher/"
    tar -C "${ROOT_DIR}/system" --exclude=__pycache__ --exclude='*.pyc' \
        --exclude='provision-apks' --exclude='*.apk' --exclude='*.apks' --exclude='*.xapk' \
        --exclude='*waydroid*' --exclude='*android*' -cf - . | tar -C "${TARGET_ROOT}/opt/herbos/system" -xf -
    if [ ! -x "${ROOT_DIR}/dist/jellyfin-player/bin/jellyfinmediaplayer" ]; then
        echo "Run python3 scripts/prepare-jellyfin.py before configuring the image." >&2
        exit 1
    fi
    mkdir -p "${TARGET_ROOT}/opt/herbos/system/jellyfin/player"
    cp -a "${ROOT_DIR}/dist/jellyfin-player/." "${TARGET_ROOT}/opt/herbos/system/jellyfin/player/"
    cp -rf "${ROOT_DIR}/assets" "${TARGET_ROOT}/opt/herbos/"

    # 2. Install keymap & OS metadata
    cp -f "${ROOT_DIR}/system/configuration/keymap.json" "${TARGET_ROOT}/etc/herbos/keymap.json"
    mkdir -p "${TARGET_ROOT}/etc/ssh/sshd_config.d" "${TARGET_ROOT}/etc/sudoers.d" "${TARGET_ROOT}/usr/local/sbin"
    cp -f "${ROOT_DIR}/system/configuration/ota.conf" "${TARGET_ROOT}/etc/herbos/ota.conf"
    python3 "${ROOT_DIR}/scripts/check-ota-keys.py"
    cp -f "${ROOT_DIR}/system/configuration/ota-signing.pub" "${TARGET_ROOT}/etc/herbos/ota-signing.pub"
    cp -f "${ROOT_DIR}/system/configuration/version" "${TARGET_ROOT}/etc/herbos/version"
    cp -f "${ROOT_DIR}/system/configuration/sshd-99-herbos-hardening.conf" "${TARGET_ROOT}/etc/ssh/sshd_config.d/99-herbos-hardening.conf"
    cp -f "${ROOT_DIR}/system/configuration/sudoers-herbos-ota" "${TARGET_ROOT}/etc/sudoers.d/herbos-ota"
    chmod 440 "${TARGET_ROOT}/etc/sudoers.d/herbos-ota"
    cat > "${TARGET_ROOT}/etc/sudoers.d/99-herbos-kiosk" << 'SUDOEOF'
Defaults !use_pty
herbos ALL=(ALL) NOPASSWD: ALL
SUDOEOF
    chmod 440 "${TARGET_ROOT}/etc/sudoers.d/99-herbos-kiosk"
    cp -f "${ROOT_DIR}/system/scripts/herbos-ota-apply" "${TARGET_ROOT}/usr/local/sbin/herbos-ota-apply"
    cp -f "${ROOT_DIR}/system/scripts/herbos-graceful-browser-stop" "${TARGET_ROOT}/usr/local/sbin/herbos-graceful-browser-stop"
    cp -f "${ROOT_DIR}/system/scripts/herbos-debian-installer" "${TARGET_ROOT}/usr/local/sbin/herbos-debian-installer"
    cp -f "${ROOT_DIR}/system/scripts/herbos-app-supervisor" "${TARGET_ROOT}/usr/local/bin/herbos-app-supervisor"
    chmod 755 "${TARGET_ROOT}/usr/local/sbin/herbos-ota-apply" "${TARGET_ROOT}/usr/local/sbin/herbos-graceful-browser-stop" "${TARGET_ROOT}/usr/local/sbin/herbos-debian-installer" "${TARGET_ROOT}/usr/local/bin/herbos-app-supervisor"
    cat > "${TARGET_ROOT}/etc/herbos/os-release" << OSEOF
NAME="HerbOS"
VERSION="${ISO_VERSION} (Television Edition)"
ID=herbos
ID_LIKE=debian
PRETTY_NAME="HerbOS ${ISO_VERSION} (Debian 13 Trixie Smart TV)"
VERSION_ID="${ISO_VERSION}"
HOME_URL="https://github.com/DoctorCuber/HerbOS"
OSEOF

    mkdir -p "${TARGET_ROOT}/etc/systemd/logind.conf.d"
    cp -f "${ROOT_DIR}/system/configuration/90-herbos-power-key.conf" "${TARGET_ROOT}/etc/systemd/logind.conf.d/"

    # Chromium keeps the streaming/launcher profiles. Brave is the general Browser app.
    mkdir -p "${TARGET_ROOT}/etc/chromium/policies/recommended" \
             "${TARGET_ROOT}/etc/chromium/policies/managed" \
             "${TARGET_ROOT}/etc/brave/policies/managed" \
             "${TARGET_ROOT}/etc/brave/policies/recommended" \
             "${TARGET_ROOT}/usr/share/keyrings" \
             "${TARGET_ROOT}/etc/apt/sources.list.d"
    cp -f "${ROOT_DIR}/system/configuration/herbos-browser.json" \
          "${TARGET_ROOT}/etc/chromium/policies/recommended/herbos-browser.json"
    cp -f "${ROOT_DIR}/system/configuration/herbos-browser.json" \
          "${TARGET_ROOT}/etc/brave/policies/recommended/herbos-browser.json"
    cp -f "${ROOT_DIR}/system/configuration/herbos-drm.json" \
          "${TARGET_ROOT}/etc/chromium/policies/managed/herbos-drm.json"
    cp -f "${ROOT_DIR}/system/configuration/chromium-master-preferences.json" \
          "${TARGET_ROOT}/etc/chromium/master_preferences"
    cp -f "${ROOT_DIR}/system/configuration/herbos-brave.json" \
          "${TARGET_ROOT}/etc/brave/policies/managed/herbos-brave.json"
    cp -f "${ROOT_DIR}/installer/archives/brave-browser-archive-keyring.gpg" \
          "${TARGET_ROOT}/usr/share/keyrings/brave-browser-archive-keyring.gpg"
    cp -f "${ROOT_DIR}/installer/archives/brave-browser.sources" \
          "${TARGET_ROOT}/etc/apt/sources.list.d/brave-browser-release.sources"

    # 3. Install CLI utilities into /usr/local/bin
    cp -f "${ROOT_DIR}/system/scripts/herbos-launch-app" "${TARGET_ROOT}/usr/local/bin/herbos-launch-app"
    cp -f "${ROOT_DIR}/system/scripts/herbos-watchdog.sh" "${TARGET_ROOT}/usr/local/bin/herbos-watchdog"
    ln -sf "/opt/herbos/system/input-manager/herbos_input_daemon.py" "${TARGET_ROOT}/usr/local/bin/herbos-input-daemon"
    ln -sf "/opt/herbos/system/input-manager/herbos_xbox360_mapper.py" "${TARGET_ROOT}/usr/local/bin/herbos-xbox360-mapper"
    ln -sf "/opt/herbos/system/keyboard-service/herbos_keyboard_daemon.py" "${TARGET_ROOT}/usr/local/bin/herbos-keyboard-daemon"
    ln -sf "/opt/herbos/system/app-adapter/herbos_app_manager.py" "${TARGET_ROOT}/usr/local/bin/herbos-app-manager"
    chmod +x "${TARGET_ROOT}/usr/local/bin/herbos-launch-app" "${TARGET_ROOT}/usr/local/bin/herbos-watchdog"

    # 4. Install systemd service units & autologin
    cp -f "${ROOT_DIR}/system/services/"*.service "${TARGET_ROOT}/etc/systemd/system/"
    mkdir -p "${TARGET_ROOT}/etc/systemd/system/multi-user.target.wants"
    ln -sfn /etc/systemd/system/herbos-widevine.service \
            "${TARGET_ROOT}/etc/systemd/system/multi-user.target.wants/herbos-widevine.service"
    mkdir -p "${TARGET_ROOT}/opt/herbos/scripts"
    cp -f "${ROOT_DIR}/scripts/install-tailscale.sh" "${TARGET_ROOT}/opt/herbos/scripts/install-tailscale.sh"
    chmod 755 "${TARGET_ROOT}/opt/herbos/scripts/install-tailscale.sh"
    cp -f "${ROOT_DIR}/system/configuration/getty-tty1-autologin.conf" \
          "${TARGET_ROOT}/etc/systemd/system/getty@tty1.service.d/override.conf"

    # 5. Install udev rules
    cp -f "${ROOT_DIR}/system/udev/99-herbos-remotes.rules" \
          "${TARGET_ROOT}/etc/udev/rules.d/99-herbos-remotes.rules"
    cp -f "${ROOT_DIR}/system/udev/99-herbos-xbox360.rules" \
          "${TARGET_ROOT}/etc/udev/rules.d/99-herbos-xbox360.rules"

    # 6. Install Kodi remote keymaps & media sources into /etc/skel
    cp -rf "${ROOT_DIR}/system/configuration/kodi/userdata/"* \
           "${TARGET_ROOT}/etc/skel/.kodi/userdata/"
    cp -f "${ROOT_DIR}/system/wayland/labwc-rc.xml" \
          "${TARGET_ROOT}/etc/skel/.config/labwc/rc.xml"

    # 7. Install Plymouth Boot Animation Theme
    cp -f "${ROOT_DIR}/assets/boot/boot-logo.png" \
          "${ROOT_DIR}/assets/boot/progress-track.png" \
          "${ROOT_DIR}/assets/boot/progress-fill.png" \
          "${ROOT_DIR}/assets/boot/herbos.plymouth" \
          "${ROOT_DIR}/assets/boot/herbos.script" \
          "${TARGET_ROOT}/usr/share/plymouth/themes/herbos/"
    cp -f "${ROOT_DIR}/system/configuration/plymouthd.conf" \
          "${TARGET_ROOT}/etc/plymouth/plymouthd.conf"
    ln -sfn /usr/share/plymouth/themes/herbos/herbos.plymouth \
            "${TARGET_ROOT}/usr/share/plymouth/themes/default.plymouth"
    cp -f "${ROOT_DIR}/system/configuration/plymouth-quit-herbos.conf" \
          "${TARGET_ROOT}/etc/systemd/system/plymouth-quit.service.d/herbos-kiosk.conf"

    log "HerbOS system configuration staged successfully in ${TARGET_ROOT}"
}

main "$@"
