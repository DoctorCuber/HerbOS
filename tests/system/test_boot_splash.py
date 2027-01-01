from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_plymouth_theme_is_animated():
    script = (REPO_ROOT / "assets/boot/herbos.script").read_text(encoding="utf-8")
    assert "Plymouth.SetRefreshFunction" in script
    assert "SetOpacity" in script
    assert "progress-fill.png" in script
    configure = (REPO_ROOT / "scripts/configure-system.sh").read_text(encoding="utf-8")
    assert "plymouthd.conf" in configure
    assert "herbos.script" in configure


def test_live_boot_uses_splash_except_installer():
    iso = (REPO_ROOT / "scripts/build-stable-iso.sh").read_text(encoding="utf-8")
    assert "quiet splash herbos.mode=live" in iso
    assert "update-initramfs -u -k all" in iso
    installer_line = next(line for line in iso.splitlines() if "herbos.mode=installer" in line and "linux " in line)
    assert "splash" not in installer_line
    installed = (REPO_ROOT / "system/scripts/herbos-debian-installer").read_text(encoding="utf-8")
    splash_cmdline = (
        "quiet splash loglevel=0 systemd.show_status=false "
        "vt.global_cursor_default=0 console=ttyS0,115200"
    )
    assert f'GRUB_CMDLINE_LINUX_DEFAULT="{splash_cmdline}"' in installed
    assert "GRUB_TIMEOUT=0" in installed
    assert "GRUB_TIMEOUT_STYLE=hidden" in installed
    assert 'GRUB_TERMINAL_OUTPUT="gfxterm"' in installed
    assert "background_color '#000000'" in installed
    assert "set timeout=0" in installed
    assert "set timeout_style=hidden" in installed
    assert "terminal_output gfxterm" in installed
    assert "if keystatus; then" in installed
    default_linux = next(
        line for line in installed.splitlines()
        if "linux /boot/${vmlinuz_name}" in line and "single" not in line
    )
    assert splash_cmdline in default_linux
    assert "console=tty0" not in default_linux
    recovery_linux = next(
        line for line in installed.splitlines()
        if "linux /boot/${vmlinuz_name}" in line and "single" in line
    )
    assert "console=ttyS0,115200" in recovery_linux
    kiosk = (REPO_ROOT / "system/services/herbos-kiosk.service").read_text(encoding="utf-8")
    assert "StandardOutput=journal" in kiosk
    assert "journal+console" not in kiosk


def test_ota_ships_splash_theme_and_enables_it():
    ota = (REPO_ROOT / "scripts/build-beta-ota.py").read_text(encoding="utf-8")
    assert "usr/share/plymouth/themes/herbos/" in ota
    assert "etc/plymouth/plymouthd.conf" in ota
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
