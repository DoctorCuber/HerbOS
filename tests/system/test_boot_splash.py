from pathlib import Path
import os
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECK_INITRD = REPO_ROOT / "scripts/check-initrd-plymouth.py"


def _write_cpio_initrd(root: Path, dest: Path) -> None:
    listing = subprocess.check_output(["find", ".", "-print"], cwd=root, text=True)
    raw = dest.with_suffix(dest.suffix + ".raw")
    with raw.open("wb") as fh:
        subprocess.run(
            ["cpio", "-o", "-H", "newc", "--quiet"],
            cwd=root,
            input=listing,
            text=True,
            stdout=fh,
            check=True,
        )
    with dest.open("wb") as fh:
        subprocess.run(["gzip", "-c", str(raw)], stdout=fh, check=True)


def test_plymouth_theme_is_animated():
    script = (REPO_ROOT / "assets/boot/herbos.script").read_text(encoding="utf-8")
    assert "Plymouth.SetRefreshFunction" in script
    assert "SetOpacity" in script
    assert "progress-fill.png" in script
    configure = (REPO_ROOT / "scripts/configure-system.sh").read_text(encoding="utf-8")
    assert "plymouthd.conf" in configure
    assert "herbos.script" in configure
    assert "default.plymouth" in configure


def test_live_boot_uses_splash_except_installer():
    iso = (REPO_ROOT / "scripts/build-stable-iso.sh").read_text(encoding="utf-8")
    assert "quiet splash herbos.mode=live" in iso
    assert "update-initramfs -u -k all" in iso
    assert "install-plymouth.sh" in iso
    assert "check-initrd-plymouth.py" in iso
    installer_line = next(line for line in iso.splitlines() if "herbos.mode=installer" in line and "linux " in line)
    assert "splash" not in installer_line
    installed = (REPO_ROOT / "system/scripts/herbos-debian-installer").read_text(encoding="utf-8")
    assert 'GRUB_CMDLINE_LINUX_DEFAULT="quiet splash console=ttyS0,115200 console=tty0"' in installed
    kiosk = (REPO_ROOT / "system/services/herbos-kiosk.service").read_text(encoding="utf-8")
    assert "StandardOutput=journal" in kiosk
    assert "journal+console" not in kiosk


def test_ota_ships_splash_theme_and_enables_it():
    ota = (REPO_ROOT / "scripts/build-beta-ota.py").read_text(encoding="utf-8")
    assert "usr/share/plymouth/themes/herbos/" in ota
    assert "etc/plymouth/plymouthd.conf" in ota
    assert "OTA package is missing Plymouth files needed to rebuild the initrd" in ota
    apply = (REPO_ROOT / "system/scripts/herbos-ota-apply").read_text(encoding="utf-8")
    assert "enable_boot_splash" in apply
    assert "update-initramfs" in apply


def test_ota_apply_adds_splash_to_grub(tmp_path):
    import importlib.machinery
    import importlib.util

    loader = importlib.machinery.SourceFileLoader(
        "herbos_ota_apply", str(REPO_ROOT / "system/scripts/herbos-ota-apply")
    )
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)

    root = tmp_path / "tv"
    grub = root / "etc/default/grub"
    grub.parent.mkdir(parents=True)
    grub.write_text('GRUB_CMDLINE_LINUX_DEFAULT="quiet console=ttyS0,115200 console=tty0"\n', encoding="utf-8")
    backup = tmp_path / "backup"
    backup.mkdir()
    backed_up = []
    added = []
    module.enable_boot_splash(root, backup, backed_up, added)
    assert "splash" in grub.read_text(encoding="utf-8")
    assert "etc/default/grub" in backed_up
    assert "splash" not in (backup / "etc/default/grub").read_text(encoding="utf-8")


def test_session_keeps_plymouth_until_compositor_ready():
    session = (REPO_ROOT / "system/wayland/herbos-session.sh").read_text(encoding="utf-8")
    quit_index = session.index("quit_plymouth_when_compositor_ready")
    compositor_index = session.index('echo "[HerbOS-SESSION] Starting Wayland Compositor')
    assert quit_index < compositor_index
    assert "wayland-0" in session
    assert "plymouth quit --retain-splash" in session
    assert session.index("plymouth quit --retain-splash") > session.index("quit_plymouth_when_compositor_ready()")
    drop_in = (REPO_ROOT / "system/configuration/plymouth-quit-herbos.conf").read_text(encoding="utf-8")
    assert "compositor-ready" in drop_in


def test_initrd_check_fails_when_plymouth_files_are_missing(tmp_path):
    tree = tmp_path / "empty"
    tree.mkdir()
    (tree / "init").write_text("#!/bin/sh\n", encoding="utf-8")
    initrd = tmp_path / "missing-plymouth.img"
    _write_cpio_initrd(tree, initrd)
    result = subprocess.run(
        [sys.executable, str(CHECK_INITRD), str(initrd)],
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": os.environ.get("PATH", "")},
    )
    assert result.returncode != 0
    assert "missing Plymouth files" in result.stderr
    assert "plymouthd" in result.stderr
    assert "herbos theme" in result.stderr
    assert "plymouthd.conf" in result.stderr


def test_initrd_check_passes_when_plymouth_files_are_present(tmp_path):
    tree = tmp_path / "root"
    (tree / "usr/sbin").mkdir(parents=True)
    (tree / "usr/share/plymouth/themes/herbos").mkdir(parents=True)
    (tree / "etc/plymouth").mkdir(parents=True)
    (tree / "usr/sbin/plymouthd").write_text("daemon", encoding="utf-8")
    (tree / "usr/share/plymouth/themes/herbos/herbos.plymouth").write_text("[script]\n", encoding="utf-8")
    (tree / "etc/plymouth/plymouthd.conf").write_text("[Daemon]\nTheme=herbos\n", encoding="utf-8")
    initrd = tmp_path / "with-plymouth.img"
    _write_cpio_initrd(tree, initrd)
    result = subprocess.run(
        [sys.executable, str(CHECK_INITRD), str(initrd)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "herbos theme" in result.stdout
