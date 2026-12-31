#!/usr/bin/env python3
"""Retire unused integration files and move leftover RL TV identity onto HerbOS.

Older appliers handle replacements but have no removal list. Run this migration
before the new backend starts. Do not remove user packages, profiles or images.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

IDENTITY_DIRS = (
    ("opt/rltv", "opt/herbos"),
    ("etc/rltv", "etc/herbos"),
    ("var/lib/rltv", "var/lib/herbos"),
)
OLD_HOSTNAMES = {"rltv", "rltv-os", "herbos-os"}
HERBOS_UNITS = (
    "herbos-backend.service",
    "herbos-ota.service",
    "herbos-input.service",
    "herbos-keyboard.service",
    "herbos-kiosk.service",
    "herbos-watchdog.service",
    "herbos-widevine.service",
    "herbos-xbox360.service",
    "herbos-cec.service",
    "herbos-voice.service",
)
PREVIOUS_UNITS = tuple(unit.replace("herbos-", "rltv-", 1) for unit in HERBOS_UNITS)


def obsolete_files():
    # Archive the old Kodi service alongside the Beta 4 rollback, never its user data.
    for prefix in ("opt/herbos", "opt/rltv"):
        brand = "herbos" if prefix.endswith("herbos") else "rltv"
        for name in ("addon.xml", "art/active.png", "art/field.png", "art/focus.png",
                     "art/mark.png", "art/night.png", "client.py", "playback.py", "remote.xml",
                     "resources/skins/Default/720p/Library.xml", "service.py"):
            yield f"{prefix}/system/jellyfin/{name}"
        # The separate Jellyfin prototype shipped two files absent from the main branch.
        for name in ("jellyfin_connect.html", f"{brand}_jellyfin_client.py"):
            yield f"{prefix}/system/app-adapter/{name}"
        for source in ("netflix_tv", "sonyliv_tv"):
            for suffix in ("css", "js"):
                yield f"{prefix}/system/app-adapter/chromium-tv-extension/{source}.{suffix}"
        for folder in ("", "app-adapter/"):
            for module in (f"{brand}_waydroid_manager", f"{brand}_waydroid_service", f"{brand}_android_app_manager"):
                yield f"{prefix}/system/{folder}{module}.py"
        yield f"{prefix}/system/app-adapter/{brand}_android_routes.py"
        yield f"{prefix}/system/install_waydroid.sh"
        yield f"{prefix}/system/services/{brand}-waydroid.service"
        for command in (f"{brand}-launch-android", f"{brand}-waydroid-session-keeper", f"{brand}-waydroid-prepare"):
            yield f"{prefix}/system/scripts/{command}"
            yield f"usr/local/bin/{command}"


def current_version(root):
    for rel in ("etc/herbos/version", "etc/rltv/version"):
        path = root / rel
        if path.is_file():
            return path.read_text().strip()
    return ""


def find_snapshot(root, current):
    snapshots = []
    for rel in ("var/lib/herbos/ota/rollback", "var/lib/rltv/ota/rollback"):
        rollback = root / rel
        if rollback.is_dir():
            snapshots.extend(rollback.glob("*/recovery.json"))
    for info in sorted(snapshots, key=lambda p: p.lstat().st_mtime_ns, reverse=True):
        if info.resolve() != info or not re.fullmatch(r"v?\d+\.\d+\.\d+(-[\w.-]+)?", info.parent.name):
            continue
        try:
            data = json.loads(info.read_text())
        except (OSError, ValueError):
            continue
        if (isinstance(data, dict) and data.get("status") == "applied"
                and data.get("fromVersion") == info.parent.name and data.get("toVersion") == current
                and isinstance(data.get("backedUpFiles"), list)):
            return info, data
    return None


def copy_missing_tree(src, dest):
    for path in src.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        target = dest / path.relative_to(src)
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def migrate_identity(root):
    root = Path(root)
    for old_rel, new_rel in IDENTITY_DIRS:
        old, new = root / old_rel, root / new_rel
        if old.is_dir() and not old.is_symlink() and not new.exists():
            new.parent.mkdir(parents=True, exist_ok=True)
            old.rename(new)
        elif old.is_dir() and not old.is_symlink() and new.is_dir() and old_rel != "opt/rltv":
            copy_missing_tree(old, new)
        if new.exists() and not old.exists() and not old.is_symlink():
            old.symlink_to(new.name)

    hostname = root / "etc/hostname"
    if hostname.is_file() and hostname.read_text().strip() in OLD_HOSTNAMES:
        hostname.write_text("herbos\n", encoding="utf-8")

    if root != Path("/") or os.geteuid() != 0:
        return
    for unit in PREVIOUS_UNITS:
        subprocess.run(["systemctl", "disable", "--now", unit], check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for unit in HERBOS_UNITS:
        if (root / "etc/systemd/system" / unit).is_file():
            subprocess.run(["systemctl", "enable", unit], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["systemctl", "daemon-reload"], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def migrate(root):
    root = root.resolve()
    migrate_identity(root)
    files = [root / name for name in obsolete_files()]
    pending = [p for p in files if p.is_file() and p.resolve() == p]
    if not pending:
        return
    current = current_version(root)
    snapshot = find_snapshot(root, current)
    if not snapshot:
        print("Recovery snapshot unavailable. Skipping removal of unused files.")
        return
    info, data = snapshot
    backed_up = data["backedUpFiles"]
    for path in pending:
        name = str(path.relative_to(root))
        backup = info.parent / "files" / name
        if backup.resolve() != backup:
            raise RuntimeError("Unexpected symlink in recovery directory")
        if name not in backed_up:
            backup.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=backup.parent, delete=False) as tmp:
                with path.open("rb") as src:
                    shutil.copyfileobj(src, tmp)
                os.fchmod(tmp.fileno(), path.stat().st_mode & 0o777)
                tmp.flush()
                os.fsync(tmp.fileno())
            os.replace(tmp.name, backup)
            backed_up.append(name)
        if not backup.is_file() or backup.read_bytes() != path.read_bytes():
            raise RuntimeError(f"Cannot verify recovery copy for {name}")

    # Commit all recovery entries before removing any files, including on retry.
    with tempfile.NamedTemporaryFile(mode="w", dir=info.parent, delete=False) as tmp:
        json.dump(data, tmp, indent=2)
        os.fchmod(tmp.fileno(), info.stat().st_mode & 0o777)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, info)
    os.sync()
    for path in pending:
        path.unlink()


if __name__ == "__main__":
    migrate(Path("/"))
