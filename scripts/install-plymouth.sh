#!/usr/bin/env bash
# Install Plymouth into a HerbOS root filesystem so update-initramfs can pack it.
# Usage:
#   scripts/install-plymouth.sh              # install on this machine
#   scripts/install-plymouth.sh --root DIR   # install into a mounted chroot/rootfs
set -euo pipefail

TARGET_ROOT="/"
if [ "${1:-}" = "--root" ]; then
    TARGET_ROOT="${2:?Supply the target root directory}"
fi

PACKAGES=(plymouth plymouth-label fonts-dejavu-core)

run_root() {
    if [ "$(id -u)" -eq 0 ]; then
        "$@"
    elif command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then
        sudo "$@"
    else
        echo "Root privileges are required to install Plymouth." >&2
        exit 1
    fi
}

MOUNTS=()
cleanup_mounts() {
    local i
    for ((i=${#MOUNTS[@]}-1; i>=0; i--)); do
        run_root umount "${MOUNTS[$i]}" 2>/dev/null || true
    done
}

bind_chroot() {
    local root="$1"
    local spec src dst
    for spec in "proc:${root}/proc" "sys:${root}/sys" "dev:${root}/dev" "dev/pts:${root}/dev/pts"; do
        src="/${spec%%:*}"
        dst="${spec#*:}"
        run_root mkdir -p "${dst}"
        if ! mountpoint -q "${dst}"; then
            run_root mount --bind "${src}" "${dst}"
            MOUNTS+=("${dst}")
        fi
    done
    if [ -e /etc/resolv.conf ]; then
        run_root cp -L /etc/resolv.conf "${root}/etc/resolv.conf"
    fi
}

plymouth_present() {
    local root="$1"
    run_root chroot "${root}" /usr/bin/test -x /usr/sbin/plymouthd
}

if [ "${TARGET_ROOT}" = "/" ]; then
    run_root env DEBIAN_FRONTEND=noninteractive apt-get update -y
    run_root env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold "${PACKAGES[@]}"
    command -v plymouthd >/dev/null || test -x /usr/sbin/plymouthd
    exit 0
fi

trap cleanup_mounts EXIT
bind_chroot "${TARGET_ROOT}"
if ! plymouth_present "${TARGET_ROOT}"; then
    run_root chroot "${TARGET_ROOT}" /usr/bin/env DEBIAN_FRONTEND=noninteractive apt-get update -y
    run_root chroot "${TARGET_ROOT}" /usr/bin/env DEBIAN_FRONTEND=noninteractive \
        apt-get install -y --no-install-recommends \
        -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold "${PACKAGES[@]}"
fi
if ! plymouth_present "${TARGET_ROOT}"; then
    echo "Plymouth was installed, but /usr/sbin/plymouthd is missing inside ${TARGET_ROOT}." >&2
    exit 1
fi
if ! run_root chroot "${TARGET_ROOT}" /usr/bin/test -r /usr/share/plymouth/themes/herbos/herbos.plymouth; then
    echo "HerbOS Plymouth theme is missing inside ${TARGET_ROOT}." >&2
    exit 1
fi
run_root mkdir -p "${TARGET_ROOT}/etc/plymouth"
if [ -f "${TARGET_ROOT}/opt/herbos/system/configuration/plymouthd.conf" ]; then
    run_root cp -f "${TARGET_ROOT}/opt/herbos/system/configuration/plymouthd.conf" \
        "${TARGET_ROOT}/etc/plymouth/plymouthd.conf"
fi
run_root chroot "${TARGET_ROOT}" /usr/sbin/plymouth-set-default-theme herbos
