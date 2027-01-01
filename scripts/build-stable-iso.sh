#!/usr/bin/env bash
# Build a standalone BIOS/UEFI installer from a checksum-pinned Debian live base.
# Use a clean checkout after build-launcher.sh and build-beta-ota.py.
set -euo pipefail
umask 022
repo="$(cd "$(dirname "$0")/.." && pwd)"
version="$(cat "$repo/system/configuration/version")"
[[ $EUID = 0 && $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 1
python3 "$repo/scripts/check-ota-keys.py" || {
    echo "OTA signing keys do not match" >&2
    exit 1
}
base=$(realpath "${1:?Supply the pinned HerbOS 1.6.4 amd64 ISO}")
out="$repo/dist/$version"
# Installer revisions do not change the installed OS version or OTA channel.
image_version="$version"
name="HerbOS-$image_version-amd64.iso"
package="herbos-$version-amd64.tar.gz"
test ! -e "$out/$name"
case "$(sha256sum "$base" | cut -d" " -f1)" in
    096286187bce25523e6cb02b3adbcdbf7a3db9bba8a52ffcdd9565b67d8bc13f) ;;
    *) echo "Unknown base ISO" >&2; exit 1 ;;
esac
if [[ ! -f $out/$package || ! -f $out/$package.sha256 ]]; then
    echo "Build the $version update package first:" >&2
    echo "  ./scripts/build-launcher.sh" >&2
    echo "  python3 scripts/prepare-jellyfin.py" >&2
    echo "  python3 scripts/prepare-overlay.py" >&2
    echo "  python3 scripts/prepare-mirror.py" >&2
    echo "  python3 scripts/build-beta-ota.py" >&2
    exit 1
fi
(cd "$out"; sha256sum -c "$package.sha256")
build=$(mktemp -d /var/tmp/herbos-iso.XXXXXXXX)
cleanup_iso() {
    if [[ -n ${root:-} ]]; then
        umount "$root/dev/pts" 2>/dev/null || true
        umount "$root/dev" 2>/dev/null || true
        umount "$root/proc" 2>/dev/null || true
        umount "$root/sys" 2>/dev/null || true
        umount "$root/run" 2>/dev/null || true
    fi
    rm -rf -- "$build"
}
trap cleanup_iso EXIT
root="$build/root"
disc="$build/disc"
mkdir -p "$disc"/{boot/grub,live}
xorriso -osirrox on -indev "$base" -extract /boot/grub "$disc/boot/grub" \
    -extract /efi.img "$disc/efi.img" -extract /efi "$disc/efi" -extract /.disk "$disc/.disk"
xorriso -osirrox on -indev "$base" \
    -extract /boot/vmlinuz "$disc/boot/vmlinuz" \
    -extract /boot/initrd.img "$disc/boot/initrd.img" \
    -extract /live/filesystem.squashfs "$build/base.squashfs"
unsquashfs -no-progress -d "$root" "$build/base.squashfs"

# The 1.6.4 base still carries the previous rltv account and paths.
# Convert that identity before the HerbOS overlay is applied.
if grep -q '^rltv:' "$root/etc/passwd"; then
    sed -i -E 's/^rltv-ota:/herbos-ota:/; s/^rltv:/herbos:/' \
        "$root/etc/passwd" "$root/etc/shadow" "$root/etc/group" "$root/etc/gshadow"
    sed -i 's#/home/rltv#/home/herbos#g; s#/var/lib/rltv/#/var/lib/herbos/#g' "$root/etc/passwd"
    sed -i -E 's/\brltv-ota\b/herbos-ota/g; s/\brltv\b/herbos/g' \
        "$root/etc/group" "$root/etc/gshadow" "$root/etc/subuid" "$root/etc/subgid"
    if [[ -d $root/home/rltv && ! -e $root/home/herbos ]]; then
        mv "$root/home/rltv" "$root/home/herbos"
    fi
fi
rm -rf "$root/opt/rltv" "$root/opt/herbos" "$root/etc/rltv" "$root/var/lib/rltv" \
    "$root/usr/share/plymouth/themes/rltv" "$root/etc/systemd/system/herbos-waydroid.service" \
    "$root/etc/calamares/branding/rltv"
rm -f "$root"/etc/systemd/system/rltv-*.service \
    "$root"/etc/systemd/system/*.wants/rltv-*.service \
    "$root"/etc/systemd/system/*.target.wants/rltv-*.service \
    "$root"/usr/local/bin/rltv-* "$root"/usr/local/sbin/rltv-* \
    "$root"/etc/udev/rules.d/99-rltv-*.rules \
    "$root"/etc/sudoers.d/*rltv* \
    "$root"/etc/ssh/sshd_config.d/*rltv* \
    "$root"/etc/profile.d/zz-rltv-kiosk.sh \
    "$root"/etc/NetworkManager/conf.d/10-rltv-auto-dhcp.conf \
    "$root"/etc/systemd/logind.conf.d/90-rltv-power-key.conf \
    "$root"/etc/modules-load.d/rltv-hw.conf
# The 1.6.4 login files still exec the deleted RLTV session on tty1.
# Leaving that hook in place makes the kiosk restart forever.
python3 - "$root" <<'PY'
from pathlib import Path
import sys
root = Path(sys.argv[1])
hook = (
    'if [ -z "${DISPLAY:-}" ] && [ -z "${WAYLAND_DISPLAY:-}" ] && '
    '[ "$(tty 2>/dev/null || true)" = "/dev/tty1" ]; then\n'
    "    exec /opt/rltv/system/wayland/rltv-session.sh\n"
    "fi\n"
)
for rel in ("home/herbos/.profile", "etc/skel/.profile", "home/herbos/.bashrc", "etc/skel/.bashrc"):
    path = root / rel
    if path.is_file():
        text = path.read_text()
        if hook in text:
            path.write_text(text.replace(hook, ""))
PY
mkdir -p "$root/var/lib/herbos/ota"/{downloads,staging,rollback}
if id_line=$(grep '^herbos-ota:' "$root/etc/passwd"); then
    ota_uid=$(cut -d: -f3 <<<"$id_line")
    ota_gid=$(cut -d: -f4 <<<"$id_line")
    chown -R "$ota_uid:$ota_gid" "$root/var/lib/herbos/ota"
fi
echo herbos > "$root/etc/hostname"
sed -i 's/\brltv-os\b/herbos/g' "$root/etc/hosts"
"$repo/scripts/configure-system.sh" "$build/overlay"
# The pinned base image ships Chromium. Add Brave for the general Browser app.
"$repo/scripts/install-brave.sh" --root "$root"
# Tailscale is part of the installed OS so Settings can sign in without a later download.
"$repo/scripts/install-tailscale.sh" --root "$root"
chown -R root:root "$build/overlay"
chmod -R a+rX,go-w "$build/overlay"
chmod 440 "$build/overlay/etc/sudoers.d/herbos-ota"
cp -af "$build/overlay/." "$root/"
cp "$root/etc/herbos/os-release" "$root/etc/os-release"
# Overlay copies the HerbOS theme. Install Plymouth afterwards so the rebuilt
# initrd can pack plymouthd, the herbos theme, and plymouthd.conf.
"$repo/scripts/install-plymouth.sh" --root "$root"
mkdir -p "$root/home/herbos/.kodi/userdata" \
    "$root/etc/systemd/system/multi-user.target.wants" \
    "$root/etc/systemd/system/graphical.target.wants"
for svc in herbos-backend herbos-input herbos-keyboard herbos-xbox360 herbos-watchdog herbos-ota herbos-widevine herbos-cec herbos-chromium-flush; do
    ln -sfn "/etc/systemd/system/${svc}.service" \
        "$root/etc/systemd/system/multi-user.target.wants/${svc}.service"
done
ln -sfn /etc/systemd/system/herbos-kiosk.service \
    "$root/etc/systemd/system/multi-user.target.wants/herbos-kiosk.service"
ln -sfn /etc/systemd/system/herbos-kiosk.service \
    "$root/etc/systemd/system/graphical.target.wants/herbos-kiosk.service"
cp -a "$root/etc/skel/.kodi/userdata/." "$root/home/herbos/.kodi/userdata/"
chown -R 1001:1001 "$root/home/herbos/.kodi"
chmod -R a+rX,go-w "$root/opt/herbos" "$root/etc/herbos" "$root/etc/skel/.kodi"
chmod 755 "$root"/opt/herbos/system/{scripts/*,wayland/herbos-session.sh}
chmod 755 "$root"/usr/local/{bin/herbos-{launch-app,app-supervisor,watchdog},sbin/herbos-*}
chmod 644 "$root"/etc/systemd/system/herbos-*.service "$root"/etc/systemd/system/getty@tty1.service.d/override.conf
rm -f "$root/etc/systemd/system/getty@tty1.service.d/autologin.conf"
# Include the actual OTA runtime in the installation image, excluding only
# OTA-specific migration files and masks for already retired services.
tar -xzf "$out/$package" -C "$root" --exclude='*/retire_legacy.py' --exclude='*waydroid*' --exclude='*/15-retire-legacy.conf'
cmp "$root/etc/herbos/ota-signing.pub" "$repo/system/configuration/ota-signing.pub"
grep -qx 'OTA_CHANNEL=stable' "$root/etc/herbos/ota.conf"
grep -qx 'OTA_SOURCE=github' "$root/etc/herbos/ota.conf"
grep -qx 'OTA_GITHUB_REPO=DoctorCuber/HerbOS' "$root/etc/herbos/ota.conf"
grep -q -- '--autologin herbos' "$root/etc/systemd/system/getty@tty1.service.d/override.conf"

# No inherited account passwords, network state, SSH keys or machine identity.
rm -rf "$root/root/.ssh" "$root/home/rinix" "$root/home/herbos/.ssh" "$root/var/log/journal/"*
rm -f "$root/etc/systemd/system/serial-getty@ttyS0.service.d/autologin.conf"
if [[ -f $root/etc/sudoers.d/99-herbos-kiosk ]]; then
    sed -i '/^rinix[[:space:]]/d' "$root/etc/sudoers.d/99-herbos-kiosk"
fi
rm -f "$root"/etc/{subuid-,subgid-,passwd-,group-,shadow-,gshadow-,sudoers.d/rinix,ssh/ssh_host_*,machine-id} \
    "$root"/var/lib/{dbus/machine-id,systemd/random-seed,NetworkManager/secret_key} \
    "$root"/etc/NetworkManager/system-connections/* "$root"/var/backups/{passwd,shadow,group,gshadow}.bak
sed -i -E '/^rinix:/d; s/^(root|herbos):[^:]*:/\1:!:/' "$root/etc/shadow"
sed -i '/^rinix:/d' "$root"/etc/{passwd,group,gshadow,subuid,subgid}
for db in "$root"/etc/{group,gshadow}; do
    sed -i -E 's/([:,])rinix,/\1/g;s/,rinix$//;s/:rinix$/:/' "$db"
done
echo uninitialized > "$root/etc/machine-id"
ln -sfn /etc/machine-id "$root/var/lib/dbus/machine-id"
rm -f "$root/etc/resolv.conf"
touch "$root/etc/resolv.conf"
rm -f "$root"/usr/share/doc/python3-aiohttp/examples/server.{key,crt}
find "$root/var/log" -type f -exec truncate -s0 {} +
find "$root/var/cache/apt/archives" -name '*.deb' -delete
if find "$root" \( -iname '*waydroid*' -o -iname '*widevinecdm*' -o -name 'rinix*' -o -name '*.apk' -o -name '*.key' -o -name 'ssh_host_*_key' -o -name 'authorized_keys' \) -print -quit | grep -q .; then
    echo "Unexpected private key or retired runtime in staging" >&2
    exit 1
fi
awk -F: '$2 !~ /^[!*]/ {exit 1}' "$root/etc/shadow"
test -s "$root/opt/herbos/system/scripts/herbos-install-confirm.py"
if [[ $(uname -m) == x86_64 ]]; then
    chroot "$root" /usr/bin/python3 -IB -c 'import curses, evdev'
else
    test -f "$root/usr/lib/python3/dist-packages/evdev/__init__.py"
    test -x "$root/usr/bin/python3"
fi
test -x "$root/opt/herbos/system/mirror/runtime/uxplay"
test -x "$root/opt/herbos/system/jellyfin/player/bin/jellyfinmediaplayer"
test -x "$root/opt/herbos/system/wayland/herbos-cage"
test ! -e "$root/etc/profile.d/zz-rltv-kiosk.sh"
if grep -R -n 'rltv-session.sh' "$root/home/herbos" "$root/etc/skel" "$root/etc/profile.d" >/dev/null; then
    echo "Legacy RLTV login hook is still present" >&2
    exit 1
fi
grep -q '^herbos-ota:.*:/var/lib/herbos/ota:' "$root/etc/passwd"
# Live boot uses the ISO initrd. Rebuild it after Plymouth and the HerbOS theme
# are in the root filesystem, then refuse to ship an initrd without those files.
if [[ $(uname -m) != x86_64 ]]; then
    echo "Plymouth initrd rebuild requires an x86_64 build host" >&2
    exit 1
fi
mount --bind /dev "$root/dev"
mount --bind /dev/pts "$root/dev/pts"
mount -t proc proc "$root/proc"
mount -t sysfs sysfs "$root/sys"
mount -t tmpfs tmpfs "$root/run"
mkdir -p "$root/etc/plymouth"
cp -f "$repo/system/configuration/plymouthd.conf" "$root/etc/plymouth/plymouthd.conf"
chroot "$root" /usr/sbin/plymouth-set-default-theme herbos
chroot "$root" /usr/sbin/update-initramfs -u -k all
rebuilt_initrd=$(ls -1t "$root"/boot/initrd.img-* | head -n 1)
test -s "$rebuilt_initrd"
python3 "$repo/scripts/check-initrd-plymouth.py" "$rebuilt_initrd"
cp -f "$rebuilt_initrd" "$disc/boot/initrd.img"
python3 "$repo/scripts/check-initrd-plymouth.py" "$disc/boot/initrd.img"
umount "$root/run" "$root/sys" "$root/proc" "$root/dev/pts" "$root/dev"
cat > "$disc/boot/grub/grub.cfg" <<CFG
set default=0
set timeout=6
insmod all_video
insmod gfxterm
insmod part_gpt
insmod part_msdos
set menu_color_normal=white/black
set menu_color_highlight=black/white
menuentry "HerbOS $version - Try live" {
    linux /boot/vmlinuz boot=live components quiet splash herbos.mode=live username=herbos hostname=herbos console=ttyS0,115200 console=tty0
    initrd /boot/initrd.img
}
menuentry "Install HerbOS $image_version - choose a disk and confirm" {
    linux /boot/vmlinuz boot=live components quiet herbos.mode=installer username=herbos hostname=herbos console=ttyS0,115200 console=tty0
    initrd /boot/initrd.img
}
menuentry "HerbOS $version - HDMI compatibility (1280x720)" {
    linux /boot/vmlinuz boot=live components quiet splash herbos.mode=live video=1280x720 username=herbos hostname=herbos console=ttyS0,115200 console=tty0
    initrd /boot/initrd.img
}
CFG
mksquashfs "$root" "$disc/live/filesystem.squashfs" -noappend -no-progress -comp zstd -Xcompression-level 8 -processors 4
# Rebuild BIOS and UEFI partition bounds for the new SquashFS size.
xorriso -as mkisofs -R -V "HERBOS_${image_version//[.-]/_}" \
    --grub2-mbr "--interval:local_fs:0s-15s:zero_mbrpt,zero_gpt,zero_apm:$base" \
    --protective-msdos-label -partition_cyl_align off -efi-boot-part --efi-boot-image \
    -c boot.catalog -b boot/grub/i386-pc/eltorito.img -no-emul-boot -boot-load-size 4 \
    -boot-info-table --grub2-boot-info -eltorito-alt-boot -e efi.img -no-emul-boot \
    -o "$build/$name" "$disc"
xorriso -indev "$build/$name" -report_el_torito plain > "$build/boot.txt"
grep -q BIOS "$build/boot.txt"
grep -q UEFI "$build/boot.txt"
install -m 644 "$build/$name" "$out/$name"
(cd "$out"; sha256sum "$name" | tee "$name.sha256")
