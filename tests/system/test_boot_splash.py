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
    assert "OTA package is missing Plymouth files needed to rebuild the initrd" in ota
    apply = (REPO_ROOT / "system/scripts/herbos-ota-apply").read_text(encoding="utf-8")
    assert "enable_boot_splash" in apply
    assert "update-initramfs" in apply


def _load_ota_apply():
    import importlib.machinery
    import importlib.util

    loader = importlib.machinery.SourceFileLoader(
        "herbos_ota_apply", str(REPO_ROOT / "system/scripts/herbos-ota-apply")
    )
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def _force_live_root(module, root, monkeypatch):
    real_resolve = type(root).resolve
    real_root = real_resolve(root)

    def resolve_as_live_root(self, *args, **kwargs):
        resolved = real_resolve(self, *args, **kwargs)
        if resolved == real_root:
            return type(root)("/")
        return resolved

    monkeypatch.setattr(module.Path, "resolve", resolve_as_live_root)


def test_ota_apply_adds_splash_to_grub(tmp_path):
    module = _load_ota_apply()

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


def test_ota_splash_setup_fails_if_update_grub_fails(tmp_path, monkeypatch):
    import subprocess

    module = _load_ota_apply()
    root = tmp_path / "tv"
    grub = root / "etc/default/grub"
    grub.parent.mkdir(parents=True)
    grub.write_text('GRUB_CMDLINE_LINUX_DEFAULT="quiet console=ttyS0,115200 console=tty0"\n', encoding="utf-8")
    backup = tmp_path / "backup"
    backup.mkdir()
    _force_live_root(module, root, monkeypatch)

    def fail_grub(cmd, check=False, timeout=None, **kwargs):
        if list(cmd)[:1] == ["update-grub"]:
            if check:
                raise subprocess.CalledProcessError(1, cmd)
            return subprocess.CompletedProcess(cmd, 1)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", fail_grub)
    try:
        module.enable_boot_splash(root, backup, [], [])
        raise AssertionError("enable_boot_splash ignored a failed update-grub")
    except RuntimeError as exc:
        assert "update-grub failed" in str(exc)


def test_ota_splash_setup_fails_if_update_initramfs_fails(tmp_path, monkeypatch):
    import subprocess

    module = _load_ota_apply()
    root = tmp_path / "tv"
    grub = root / "etc/default/grub"
    grub.parent.mkdir(parents=True)
    grub.write_text('GRUB_CMDLINE_LINUX_DEFAULT="quiet splash console=ttyS0,115200 console=tty0"\n', encoding="utf-8")
    backup = tmp_path / "backup"
    backup.mkdir()
    _force_live_root(module, root, monkeypatch)

    def fail_initramfs(cmd, check=False, timeout=None, **kwargs):
        if list(cmd)[:1] == ["update-initramfs"]:
            if check:
                raise subprocess.CalledProcessError(1, cmd)
            return subprocess.CompletedProcess(cmd, 1)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", fail_initramfs)
    try:
        module.enable_boot_splash(root, backup, [], [])
        raise AssertionError("enable_boot_splash ignored a failed update-initramfs")
    except RuntimeError as exc:
        assert "update-initramfs failed" in str(exc)


def test_ota_apply_rolls_back_when_splash_boot_update_fails(tmp_path, monkeypatch):
    import json
    import subprocess
    import sys
    import tarfile

    sys.path.insert(0, str(REPO_ROOT / "system" / "ota"))
    from herbos_ota_engine import compute_sha256

    module = _load_ota_apply()
    target = tmp_path / "tv"
    version_file = target / "etc/herbos/version"
    version_file.parent.mkdir(parents=True)
    version_file.write_text("1.7.2\n", encoding="utf-8")
    grub = target / "etc/default/grub"
    grub.parent.mkdir(parents=True, exist_ok=True)
    grub.write_text('GRUB_CMDLINE_LINUX_DEFAULT="quiet console=ttyS0,115200 console=tty0"\n', encoding="utf-8")
    _force_live_root(module, target, monkeypatch)

    stage = tmp_path / "pkg"
    theme = stage / "usr/share/plymouth/themes/herbos/herbos.plymouth"
    theme.parent.mkdir(parents=True)
    theme.write_text("Name=HerbOS\n", encoding="utf-8")
    package = tmp_path / "update.tar.gz"
    with tarfile.open(package, "w:gz") as archive:
        archive.add(theme, arcname="usr/share/plymouth/themes/herbos/herbos.plymouth")

    priv = tmp_path / "ota.key"
    pub = tmp_path / "ota.pub"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(priv)], check=True, capture_output=True)
    subprocess.run(["openssl", "pkey", "-in", str(priv), "-pubout", "-out", str(pub)], check=True, capture_output=True)

    manifest = {
        "product": "HerbOS",
        "channel": "beta",
        "latest_version": "1.7.3",
        "sha256": compute_sha256(package),
    }
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")
    payload = tmp_path / "manifest.payload"
    payload.write_bytes(canonical)
    sig = tmp_path / "manifest.sig"
    subprocess.run(
        ["openssl", "pkeyutl", "-sign", "-inkey", str(priv), "-rawin", "-in", str(payload), "-out", str(sig)],
        check=True,
        capture_output=True,
    )
    manifest["signature"] = __import__("base64").b64encode(sig.read_bytes()).decode("ascii")
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    def fail_grub(cmd, check=False, timeout=None, **kwargs):
        if list(cmd)[:1] == ["update-grub"]:
            if check:
                raise subprocess.CalledProcessError(1, cmd)
            return subprocess.CompletedProcess(cmd, 1)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", fail_grub)
    monkeypatch.setattr(module, "verify_ed25519_manifest", lambda *_args, **_kwargs: True)

    rc = module.apply_update(
        package_path=package,
        manifest_path=manifest_path,
        pubkey_path=pub,
        rollback_root=tmp_path / "rollback",
        version_file=version_file,
        target_root=target,
    )
    assert rc == 5
    assert version_file.read_text(encoding="utf-8").strip() == "1.7.2"
    assert "splash" not in grub.read_text(encoding="utf-8")
    recovery = json.loads((tmp_path / "rollback" / "1.7.2" / "recovery.json").read_text(encoding="utf-8"))
    assert recovery["status"] == "rolled_back"

