#!/usr/bin/env bash
# Install Tailscale from Tailscale's official Debian repository.
# Usage:
#   scripts/install-tailscale.sh              # install on this machine
#   scripts/install-tailscale.sh --root DIR   # install into a mounted chroot/rootfs
set -euo pipefail

TARGET_ROOT="/"
if [ "${1:-}" = "--root" ]; then
    TARGET_ROOT="${2:?Supply the target root directory}"
fi

run_root() {
    if [ "$(id -u)" -eq 0 ]; then
        "$@"
    elif command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then
        sudo "$@"
    else
        echo "Root privileges are required to install Tailscale." >&2
        exit 1
    fi
}

debian_codename() {
    local root="$1"
    if [ -r "${root}/etc/os-release" ]; then
        # shellcheck disable=SC1091
        . "${root}/etc/os-release"
        echo "${VERSION_CODENAME:-trixie}"
        return
    fi
    echo trixie
}

stage_repo() {
    local root="$1"
    local codename
    codename="$(debian_codename "${root}")"
    run_root mkdir -p "${root}/usr/share/keyrings" "${root}/etc/apt/sources.list.d"
    curl -fsSL "https://pkgs.tailscale.com/stable/debian/${codename}.noarmor.gpg" \
        | run_root tee "${root}/usr/share/keyrings/tailscale-archive-keyring.gpg" >/dev/null
    curl -fsSL "https://pkgs.tailscale.com/stable/debian/${codename}.tailscale-keyring.list" \
        | run_root tee "${root}/etc/apt/sources.list.d/tailscale.list" >/dev/null
    run_root chmod 0644 \
        "${root}/usr/share/keyrings/tailscale-archive-keyring.gpg" \
        "${root}/etc/apt/sources.list.d/tailscale.list"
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
    run_root env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends tailscale
    command -v tailscale >/dev/null
    run_root systemctl enable tailscaled.service >/dev/null 2>&1 || true
    exit 0
fi

trap cleanup_mounts EXIT
stage_repo "${TARGET_ROOT}"
bind_chroot "${TARGET_ROOT}"
run_root chroot "${TARGET_ROOT}" /usr/bin/env DEBIAN_FRONTEND=noninteractive apt-get update -y
run_root chroot "${TARGET_ROOT}" /usr/bin/env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends tailscale
if ! run_root chroot "${TARGET_ROOT}" /usr/bin/test -x /usr/bin/tailscale; then
    echo "Tailscale was installed, but /usr/bin/tailscale is missing inside ${TARGET_ROOT}." >&2
    exit 1
fi
run_root mkdir -p "${TARGET_ROOT}/etc/systemd/system/multi-user.target.wants"
run_root ln -sfn /lib/systemd/system/tailscaled.service \
    "${TARGET_ROOT}/etc/systemd/system/multi-user.target.wants/tailscaled.service"
