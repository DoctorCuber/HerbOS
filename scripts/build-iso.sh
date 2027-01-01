#!/usr/bin/env bash
# ==============================================================================
# HerbOS — Reproducible Bootable ISO Build Script (build-iso.sh)
# Builds dist/HerbOS-${ISO_VERSION}-amd64.iso (Hybrid UEFI + BIOS x86_64 Live & Installer ISO)
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DIST_DIR="${ROOT_DIR}/dist"
LOG_DIR="${DIST_DIR}/logs"
mkdir -p "${LOG_DIR}"
LOG_FILE="${LOG_DIR}/build-iso.log"

ISO_VERSION="$(cat "${ROOT_DIR}/system/configuration/version")"
ISO_NAME="HerbOS-${ISO_VERSION}-amd64.iso"
OUT_ISO="${DIST_DIR}/${ISO_NAME}"
CHROOT_DIR="${DIST_DIR}/chroot-herbos"
ISO_STAGE="${DIST_DIR}/iso-stage"
KERNEL_VER="6.12.117+deb13-amd64"

log() {
    echo "[$(date -u +"%Y-%m-%dT%H:%M:%SZ")] [BUILD-ISO] $*" | tee -a "${LOG_FILE}"
}

run_root() {
    if [ "$(id -u)" -eq 0 ]; then
        "$@"
    elif command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then
        sudo "$@"
    else
        ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new root@127.0.0.1 "$@"
    fi
}

check_prerequisites() {
    local avail_kb
    avail_kb=$(df -k "${ROOT_DIR}" | awk 'NR==2 {print $4}')
    local avail_gb=$((avail_kb / 1024 / 1024))
    log "Available storage for ISO generation: ${avail_gb} GiB"
    if [ "${avail_gb}" -lt 8 ]; then
        log "ERROR: Insufficient disk space (${avail_gb} GiB < 8 GiB)."
        exit 1
    fi

    for tool in mksquashfs xorriso grub-mkrescue; do
        if ! command -v "${tool}" >/dev/null 2>&1; then
            log "ERROR: Required ISO build tool ${tool} is not installed."
            exit 1
        fi
    done
}

prepare_launcher_and_overlay() {
    log "Step 1/5: Building production HerbOS Launcher bundle..."
    "${ROOT_DIR}/scripts/build-launcher.sh"
    python3 "${ROOT_DIR}/scripts/prepare-jellyfin.py"
}

prepare_debian13_chroot() {
    log "Step 2/5: Preparing Debian 13 (Trixie) x86_64 root filesystem at ${CHROOT_DIR}..."
    if [ ! -d "${CHROOT_DIR}/bin" ]; then
        mkdir -p "${CHROOT_DIR}"
        log "Running debootstrap for Debian 13 (trixie) amd64..."
        run_root "/usr/sbin/debootstrap --arch=amd64 trixie ${CHROOT_DIR} http://deb.debian.org/debian"
    fi

    log "Installing Debian packages from installer/package-lists/herbos.list.chroot..."
    mapfile -t ISO_PACKAGES < <(grep -vE '^(#|$)' "${ROOT_DIR}/installer/package-lists/herbos.list.chroot" | grep -v '^brave-browser$')
    run_root "mkdir -p ${CHROOT_DIR}/proc ${CHROOT_DIR}/sys ${CHROOT_DIR}/dev ${CHROOT_DIR}/dev/pts"
    run_root "mountpoint -q ${CHROOT_DIR}/proc || mount --bind /proc ${CHROOT_DIR}/proc"
    run_root "mountpoint -q ${CHROOT_DIR}/sys || mount --bind /sys ${CHROOT_DIR}/sys"
    run_root "mountpoint -q ${CHROOT_DIR}/dev || mount --bind /dev ${CHROOT_DIR}/dev"
    run_root "mountpoint -q ${CHROOT_DIR}/dev/pts || mount --bind /dev/pts ${CHROOT_DIR}/dev/pts"
    run_root "cp -L /etc/resolv.conf ${CHROOT_DIR}/etc/resolv.conf"
    run_root "chroot ${CHROOT_DIR} /usr/bin/env DEBIAN_FRONTEND=noninteractive apt-get update -y"
    run_root "chroot ${CHROOT_DIR} /usr/bin/env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ca-certificates curl ${ISO_PACKAGES[*]}"
    log "Installing Brave Browser into the ISO chroot..."
    run_root "${ROOT_DIR}/scripts/install-brave.sh --root ${CHROOT_DIR}"
    run_root "umount ${CHROOT_DIR}/dev/pts ${CHROOT_DIR}/dev ${CHROOT_DIR}/sys ${CHROOT_DIR}/proc || true"

    log "Step 3/5: Injecting HerbOS system services, launcher, Calamares installer, and branding into chroot..."
    "${ROOT_DIR}/scripts/configure-system.sh" "${DIST_DIR}/staging-rootfs"

    # Copy Calamares 3-click installer configuration into staging-rootfs /etc/calamares
    mkdir -p "${DIST_DIR}/staging-rootfs/etc/calamares/modules" \
             "${DIST_DIR}/staging-rootfs/etc/calamares/branding/herbos" \
             "${DIST_DIR}/staging-rootfs/etc/systemd/system/multi-user.target.wants" \
             "${DIST_DIR}/staging-rootfs/etc/systemd/system/graphical.target.wants"
    cp -f "${ROOT_DIR}/installer/calamares/settings.conf" "${DIST_DIR}/staging-rootfs/etc/calamares/settings.conf"
    cp -rf "${ROOT_DIR}/installer/calamares/modules/." "${DIST_DIR}/staging-rootfs/etc/calamares/modules/"
    cp -rf "${ROOT_DIR}/installer/calamares/branding/herbos/." "${DIST_DIR}/staging-rootfs/etc/calamares/branding/herbos/"
    echo "herbos" > "${DIST_DIR}/staging-rootfs/etc/hostname"
    cp -f "${DIST_DIR}/staging-rootfs/etc/herbos/os-release" "${DIST_DIR}/staging-rootfs/etc/os-release"

    ln -sf /etc/systemd/system/herbos-backend.service "${DIST_DIR}/staging-rootfs/etc/systemd/system/multi-user.target.wants/herbos-backend.service"
    ln -sf /etc/systemd/system/herbos-input.service "${DIST_DIR}/staging-rootfs/etc/systemd/system/multi-user.target.wants/herbos-input.service"
    ln -sf /etc/systemd/system/herbos-xbox360.service "${DIST_DIR}/staging-rootfs/etc/systemd/system/multi-user.target.wants/herbos-xbox360.service"
    ln -sf /etc/systemd/system/herbos-keyboard.service "${DIST_DIR}/staging-rootfs/etc/systemd/system/multi-user.target.wants/herbos-keyboard.service"
    ln -sf /etc/systemd/system/herbos-watchdog.service "${DIST_DIR}/staging-rootfs/etc/systemd/system/multi-user.target.wants/herbos-watchdog.service"
    ln -sf /etc/systemd/system/herbos-kiosk.service "${DIST_DIR}/staging-rootfs/etc/systemd/system/graphical.target.wants/herbos-kiosk.service"

    run_root "cp -a ${DIST_DIR}/staging-rootfs/. ${CHROOT_DIR}/"
    run_root "chroot ${CHROOT_DIR} /usr/sbin/useradd -m -s /bin/bash herbos 2>/dev/null || true"
    run_root "chroot ${CHROOT_DIR} /usr/bin/passwd -d herbos 2>/dev/null || true"
    run_root "cp -rf ${CHROOT_DIR}/etc/skel/. ${CHROOT_DIR}/home/herbos/ 2>/dev/null || true"
    run_root "${ROOT_DIR}/scripts/install-plymouth.sh --root ${CHROOT_DIR}"
    run_root "mkdir -p ${CHROOT_DIR}/proc ${CHROOT_DIR}/sys ${CHROOT_DIR}/dev ${CHROOT_DIR}/dev/pts"
    run_root "mountpoint -q ${CHROOT_DIR}/proc || mount --bind /proc ${CHROOT_DIR}/proc"
    run_root "mountpoint -q ${CHROOT_DIR}/sys || mount --bind /sys ${CHROOT_DIR}/sys"
    run_root "mountpoint -q ${CHROOT_DIR}/dev || mount --bind /dev ${CHROOT_DIR}/dev"
    run_root "mountpoint -q ${CHROOT_DIR}/dev/pts || mount --bind /dev/pts ${CHROOT_DIR}/dev/pts"
    run_root "chroot ${CHROOT_DIR} /usr/sbin/plymouth-set-default-theme herbos"
    run_root "chroot ${CHROOT_DIR} /usr/sbin/update-initramfs -u -k all"
    run_root "umount ${CHROOT_DIR}/dev/pts ${CHROOT_DIR}/dev ${CHROOT_DIR}/sys ${CHROOT_DIR}/proc || true"
}

assemble_iso_image() {
    log "Step 4/5: Compressing SquashFS image and staging GRUB bootloader..."
    rm -rf "${ISO_STAGE}"
    mkdir -p "${ISO_STAGE}/live" \
             "${ISO_STAGE}/boot/grub" \
             "${ISO_STAGE}/.disk"

    echo "HerbOS ${ISO_VERSION} (Debian 13 Trixie Smart Television Operating System) - amd64" > "${ISO_STAGE}/.disk/info"

    # Copy the chroot kernel and the rebuilt Plymouth initramfs, not the host initrd.
    kernel_image=$(ls -1 "${CHROOT_DIR}"/boot/vmlinuz-* | sort -V | tail -n 1)
    rebuilt_initrd=$(ls -1 "${CHROOT_DIR}"/boot/initrd.img-* | sort -V | tail -n 1)
    test -s "${kernel_image}"
    test -s "${rebuilt_initrd}"
    python3 "${ROOT_DIR}/scripts/check-initrd-plymouth.py" "${rebuilt_initrd}"
    cp -f "${kernel_image}" "${ISO_STAGE}/boot/vmlinuz"
    cp -f "${rebuilt_initrd}" "${ISO_STAGE}/boot/initrd.img"
    python3 "${ROOT_DIR}/scripts/check-initrd-plymouth.py" "${ISO_STAGE}/boot/initrd.img"

    # Copy GRUB configuration and boot splash logo
    cp -f "${ROOT_DIR}/installer/live-build/grub/grub.cfg" "${ISO_STAGE}/boot/grub/grub.cfg"
    cp -f "${ROOT_DIR}/assets/boot/boot-logo.png" "${ISO_STAGE}/boot/grub/boot-logo.png"

    # A reused chroot may still have files from an obsolete build.
    if find "${CHROOT_DIR}/opt/herbos/system" "${CHROOT_DIR}/usr/local" "${CHROOT_DIR}/etc/systemd/system" \
        \( -iname '*waydroid*' -o -iname 'herbos*android*' -o -iname '*.apk' \) -print -quit | grep -q . \
        || [ -e "${CHROOT_DIR}/usr/bin/waydroid" ]; then
        log "Refusing to package a stale runtime. Rebuild with a clean staging root and chroot."
        exit 1
    fi

    # Build SquashFS filesystem
    run_root "mksquashfs ${CHROOT_DIR} ${ISO_STAGE}/live/filesystem.squashfs -comp zstd -Xcompression-level 3 -noappend -e var/cache/apt/archives/* tmp/* >/dev/null"
    run_root "chown $(id -u):$(id -g) ${ISO_STAGE}/live/filesystem.squashfs"

    log "Step 5/5: Generating hybrid UEFI + BIOS bootable ISO at ${OUT_ISO}..."
    grub-mkrescue -o "${OUT_ISO}" "${ISO_STAGE}" -- -volid "HERBOS_${ISO_VERSION//[.-]/_}" 2>&1 | tee -a "${LOG_FILE}"

    if [ ! -f "${OUT_ISO}" ]; then
        log "ERROR: Failed to generate ${OUT_ISO}!"
        exit 1
    fi

    cd "${DIST_DIR}"
    sha256sum "${ISO_NAME}" > "${ISO_NAME}.sha256"
    md5sum "${ISO_NAME}" > "${ISO_NAME}.md5"

    log "SUCCESS: Bootable ISO generated at ${OUT_ISO}"
    ls -lh "${OUT_ISO}" "${OUT_ISO}.sha256" | tee -a "${LOG_FILE}"
}

main() {
    log "=== Starting HerbOS Reproducible ISO Build ==="
    check_prerequisites
    prepare_launcher_and_overlay
    prepare_debian13_chroot
    assemble_iso_image
    log "=== HerbOS ISO Build Complete ==="
}

main "$@"
