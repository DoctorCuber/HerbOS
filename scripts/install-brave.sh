#!/usr/bin/env bash
# Install Brave Browser from Brave's official apt repository.
# Usage:
#   scripts/install-brave.sh              # install on this machine
#   scripts/install-brave.sh --root DIR   # install into a mounted chroot/rootfs
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET_ROOT="/"
if [ "${1:-}" = "--root" ]; then
    TARGET_ROOT="${2:?Supply the target root directory}"
fi

KEY_SRC="${ROOT_DIR}/installer/archives/brave-browser-archive-keyring.gpg"
SOURCES_SRC="${ROOT_DIR}/installer/archives/brave-browser.sources"
if [ ! -s "${KEY_SRC}" ] || [ ! -s "${SOURCES_SRC}" ]; then
    echo "Brave apt keyring or sources file is missing from installer/archives." >&2
    exit 1
fi

run_root() {
    if [ "$(id -u)" -eq 0 ]; then
        "$@"
    elif command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then
        sudo "$@"
    else
        echo "Root privileges are required to install Brave Browser." >&2
        exit 1
    fi
}

stage_repo() {
    local root="$1"
    run_root mkdir -p "${root}/usr/share/keyrings" "${root}/etc/apt/sources.list.d"
    run_root install -m 0644 "${KEY_SRC}" "${root}/usr/share/keyrings/brave-browser-archive-keyring.gpg"
    run_root install -m 0644 "${SOURCES_SRC}" "${root}/etc/apt/sources.list.d/brave-browser-release.sources"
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

if [ "${TARGET_ROOT}" = "/" ]; then
    stage_repo "/"
    run_root env DEBIAN_FRONTEND=noninteractive apt-get update -y
    run_root env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends brave-browser
    command -v brave-browser >/dev/null
    exit 0
fi

trap cleanup_mounts EXIT
stage_repo "${TARGET_ROOT}"
bind_chroot "${TARGET_ROOT}"
run_root chroot "${TARGET_ROOT}" /usr/bin/env DEBIAN_FRONTEND=noninteractive apt-get update -y
run_root chroot "${TARGET_ROOT}" /usr/bin/env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends brave-browser
# Brave installs absolute symlinks. Check the binary inside the target root,
# because a host-side test -x follows those links onto this build machine.
if ! run_root chroot "${TARGET_ROOT}" /usr/bin/test -x /usr/bin/brave-browser; then
    echo "Brave Browser was installed, but /usr/bin/brave-browser is missing inside ${TARGET_ROOT}." >&2
    exit 1
fi
