#!/usr/bin/env python3
"""Install Google's Widevine CDM into Chromium from the official Chrome .deb.

The HerbOS ISO does not ship the CDM. This helper downloads Chrome, extracts only
WidevineCdm, and copies that directory to /usr/lib/chromium/WidevineCdm. Chrome
itself is never installed. After install it also turns Chromium's protected
content setting on so Netflix and the other streaming apps can play DRM video.
"""

from __future__ import annotations

import json
import logging
import os
import pwd
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

logger = logging.getLogger("herbos-widevine")

OFFICIAL_CHROME_DEB_URL = "https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb"
ALLOWED_DOWNLOAD_HOSTS = frozenset({"dl.google.com"})
CHROME_CDM_PREFIX = "opt/google/chrome/WidevineCdm"
DEFAULT_INSTALL_DIR = Path("/usr/lib/chromium/WidevineCdm")
CDM_LIBRARY_REL = Path("_platform_specific/linux_x64/libwidevinecdm.so")
DEFAULT_TV_HOME = Path("/home/herbos")
DEFAULT_PROFILES_ROOT = DEFAULT_TV_HOME / ".config" / "herbos-profiles"
PROTECTED_MEDIA_ALLOW = 1
MIN_DEB_BYTES = 1_000_000
MAX_DEB_BYTES = 250_000_000
DOWNLOAD_TIMEOUT_SECONDS = 180
ELF_MAGIC = b"\x7fELF"
EM_X86_64 = 62

_install_lock = threading.Lock()


class WidevineInstallError(Exception):
    """Raised when the Chrome package cannot be downloaded or extracted safely."""


class _AllowlistRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        _assert_official_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _assert_official_url(url: str) -> urllib.parse.ParseResult:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in ALLOWED_DOWNLOAD_HOSTS:
        raise WidevineInstallError("Widevine can only be downloaded from Google's official Chrome package URL.")
    return parsed


def _cdm_library(cdm_dir: Path) -> Path:
    return cdm_dir / CDM_LIBRARY_REL


def validate_widevine_tree(cdm_dir: Path) -> Path:
    library = _cdm_library(cdm_dir)
    if not library.is_file():
        raise WidevineInstallError("WidevineCdm is missing libwidevinecdm.so.")
    header = library.read_bytes()[:20]
    if len(header) < 20 or header[:4] != ELF_MAGIC:
        raise WidevineInstallError("Widevine library is not a valid ELF binary.")
    if header[4] != 2 or header[5] != 1:
        raise WidevineInstallError("Widevine library is not a 64-bit little-endian ELF binary.")
    machine = int.from_bytes(header[18:20], "little")
    if machine != EM_X86_64:
        raise WidevineInstallError("Widevine library is not an x86-64 binary.")
    if library.stat().st_size < 1024:
        raise WidevineInstallError("Widevine library is unexpectedly small.")
    return library


def _normalize_tar_name(name: str) -> str:
    cleaned = name.lstrip("./")
    parts = Path(cleaned).parts
    if cleaned.startswith("/") or ".." in parts:
        raise WidevineInstallError("Chrome package contains an unsafe path.")
    return cleaned


def extract_widevine_from_deb(deb_path: Path, work_dir: Path) -> Path:
    """Unpack only WidevineCdm from a Chrome .deb into work_dir."""
    deb_path = Path(deb_path)
    work_dir = Path(work_dir)
    if not deb_path.is_file():
        raise WidevineInstallError("Chrome package was not found.")
    size = deb_path.stat().st_size
    # Production downloads are checked against MIN_DEB_BYTES. Local test
    # packages may be smaller, but empty or oversized files are rejected.
    if size < 64 or size > MAX_DEB_BYTES:
        raise WidevineInstallError("Chrome package size is outside the allowed range.")

    info = subprocess.run(
        ["dpkg-deb", "--info", str(deb_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if info.returncode != 0:
        raise WidevineInstallError("Downloaded file is not a Debian package.")

    tar_path = work_dir / "chrome-fsys.tar"
    with tar_path.open("wb") as tar_file:
        proc = subprocess.run(
            ["dpkg-deb", "--fsys-tarfile", str(deb_path)],
            stdout=tar_file,
            stderr=subprocess.PIPE,
            check=False,
        )
    if proc.returncode != 0:
        raise WidevineInstallError("Could not read the Chrome package contents.")

    extract_root = work_dir / "extract"
    extract_root.mkdir(parents=True, exist_ok=True)
    selected = []
    with tarfile.open(tar_path, "r:") as archive:
        for member in archive.getmembers():
            name = _normalize_tar_name(member.name)
            if name == CHROME_CDM_PREFIX or name.startswith(CHROME_CDM_PREFIX + "/"):
                selected.append(member)
        if not selected:
            raise WidevineInstallError("Chrome package did not contain WidevineCdm.")
        archive.extractall(extract_root, members=selected, filter="data")

    cdm_dir = extract_root / CHROME_CDM_PREFIX
    validate_widevine_tree(cdm_dir)
    leftover = [p for p in extract_root.rglob("*") if p.is_file() and CHROME_CDM_PREFIX not in p.as_posix()]
    if leftover:
        raise WidevineInstallError("Extractor copied files outside WidevineCdm.")
    return cdm_dir


def download_official_chrome_deb(dest: Path, url: str = OFFICIAL_CHROME_DEB_URL) -> Path:
    _assert_official_url(url)
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    opener = urllib.request.build_opener(_AllowlistRedirectHandler)
    request = urllib.request.Request(url, headers={"User-Agent": "HerbOS-OS-Widevine-Installer"})
    try:
        with opener.open(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
            final_url = response.geturl()
            _assert_official_url(final_url)
            length_header = response.headers.get("Content-Length")
            if length_header:
                try:
                    declared = int(length_header)
                except ValueError as exc:
                    raise WidevineInstallError("Chrome package reported an invalid size.") from exc
                if declared < MIN_DEB_BYTES or declared > MAX_DEB_BYTES:
                    raise WidevineInstallError("Chrome package size is outside the allowed range.")
            written = 0
            with dest.open("wb") as out:
                while True:
                    chunk = response.read(1024 * 256)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > MAX_DEB_BYTES:
                        raise WidevineInstallError("Chrome package exceeded the allowed size.")
                    out.write(chunk)
    except WidevineInstallError:
        dest.unlink(missing_ok=True)
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        dest.unlink(missing_ok=True)
        raise WidevineInstallError(f"Could not download Google Chrome: {exc}") from exc

    if dest.stat().st_size < MIN_DEB_BYTES:
        dest.unlink(missing_ok=True)
        raise WidevineInstallError("Downloaded Chrome package is too small.")
    return dest


def _chmod_tree(root: Path) -> None:
    for dirpath, dirnames, filenames in os.walk(root):
        os.chmod(dirpath, 0o755)
        for name in filenames:
            path = Path(dirpath) / name
            mode = 0o755 if path.suffix == ".so" else 0o644
            os.chmod(path, mode)


def install_cdm_tree(source_cdm: Path, install_dir: Path) -> Path:
    source_cdm = Path(source_cdm)
    install_dir = Path(install_dir)
    validate_widevine_tree(source_cdm)
    install_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = install_dir.with_name(install_dir.name + ".new")
    backup = install_dir.with_name(install_dir.name + ".bak")
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(source_cdm, staging, symlinks=False)
    validate_widevine_tree(staging)
    _chmod_tree(staging)
    if backup.exists():
        shutil.rmtree(backup)
    replaced = False
    try:
        if install_dir.exists():
            install_dir.rename(backup)
            replaced = True
        staging.rename(install_dir)
    except OSError:
        if replaced and backup.exists() and not install_dir.exists():
            backup.rename(install_dir)
        raise
    if backup.exists():
        shutil.rmtree(backup)
    return install_dir


def install_widevine_from_chrome(
    *,
    install_dir: Optional[Path] = None,
    chrome_deb: Optional[Path] = None,
    download_url: str = OFFICIAL_CHROME_DEB_URL,
) -> Dict[str, Any]:
    """Download Chrome if needed, extract WidevineCdm, and install it for Chromium."""
    dest = Path(install_dir) if install_dir is not None else DEFAULT_INSTALL_DIR
    if not _install_lock.acquire(blocking=False):
        return {"ok": False, "message": "Widevine installation is already running."}
    try:
        with tempfile.TemporaryDirectory(prefix="herbos-widevine-") as tmp:
            work = Path(tmp)
            if chrome_deb is None:
                deb_path = download_official_chrome_deb(work / "google-chrome-stable_current_amd64.deb", download_url)
            else:
                deb_path = Path(chrome_deb)
            cdm_dir = extract_widevine_from_deb(deb_path, work)
            installed = install_cdm_tree(cdm_dir, dest)
            library = validate_widevine_tree(installed)
            logger.info("Installed Widevine CDM at %s", installed)
            if dest == DEFAULT_INSTALL_DIR:
                prepare_chromium_protected_playback(install_dir=installed)
            return {
                "ok": True,
                "message": "Widevine installed. Reopen streaming apps to play protected video.",
                "path": str(library),
                "installDir": str(installed),
                "sizeBytes": library.stat().st_size,
            }
    except WidevineInstallError as exc:
        logger.warning("Widevine install failed: %s", exc)
        return {"ok": False, "message": str(exc)}
    except OSError as exc:
        logger.warning("Widevine install failed: %s", exc)
        return {"ok": False, "message": f"Could not install Widevine: {exc}"}
    finally:
        _install_lock.release()


def cdm_library_path(install_dir: Path = DEFAULT_INSTALL_DIR) -> Path:
    return Path(install_dir) / CDM_LIBRARY_REL


def widevine_installed(install_dir: Path = DEFAULT_INSTALL_DIR) -> bool:
    library = cdm_library_path(install_dir)
    try:
        return library.is_file() and library.stat().st_size > 0
    except OSError:
        return False


def _tv_owner() -> Optional[pwd.struct_passwd]:
    try:
        return pwd.getpwnam("herbos")
    except KeyError:
        return None


def _chown_tv_path(path: Path) -> None:
    owner = _tv_owner()
    if owner is None or os.geteuid() != 0:
        return
    try:
        os.chown(path, owner.pw_uid, owner.pw_gid)
    except OSError:
        logger.debug("Could not change owner of %s", path)


def enable_profile_protected_content(profile_dir: Path) -> None:
    """Turn on Chromium's play-protected-content setting for one profile."""
    profile_dir = Path(profile_dir)
    default_dir = profile_dir / "Default"
    default_dir.mkdir(parents=True, exist_ok=True)
    prefs_path = default_dir / "Preferences"
    data: Dict[str, Any] = {}
    if prefs_path.exists():
        try:
            loaded = json.loads(prefs_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except (OSError, json.JSONDecodeError):
            data = {}
    profile = data.setdefault("profile", {})
    if not isinstance(profile, dict):
        profile = {}
        data["profile"] = profile
    defaults = profile.setdefault("default_content_setting_values", {})
    if not isinstance(defaults, dict):
        defaults = {}
        profile["default_content_setting_values"] = defaults
    defaults["protected_media_identifier"] = PROTECTED_MEDIA_ALLOW
    tmp_path = prefs_path.with_suffix(".herbos-tmp")
    tmp_path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    tmp_path.replace(prefs_path)
    _chown_tv_path(default_dir)
    _chown_tv_path(prefs_path)


def wire_widevine_into_profile(profile_dir: Path, install_dir: Path = DEFAULT_INSTALL_DIR) -> None:
    """Point a Chromium profile at the installed Widevine CDM."""
    if not widevine_installed(install_dir):
        return
    profile_dir = Path(profile_dir)
    cdm_dir = profile_dir / "WidevineCdm"
    cdm_dir.mkdir(parents=True, exist_ok=True)
    hint = cdm_dir / "latest-component-updated-widevine-cdm"
    hint.write_text(json.dumps({"Path": str(install_dir)}), encoding="utf-8")
    _chown_tv_path(profile_dir)
    _chown_tv_path(cdm_dir)
    _chown_tv_path(hint)


def _iter_profile_dirs(profiles_root: Path) -> Iterable[Path]:
    if not profiles_root.is_dir():
        return []
    return [path for path in sorted(profiles_root.iterdir()) if path.is_dir()]


def prepare_chromium_protected_playback(
    *,
    install_dir: Path = DEFAULT_INSTALL_DIR,
    profiles_root: Optional[Path] = None,
    home: Optional[Path] = None,
) -> Dict[str, Any]:
    """Enable protected content and attach Widevine to every TV browser profile."""
    home_dir = Path(home) if home is not None else DEFAULT_TV_HOME
    root = Path(profiles_root) if profiles_root is not None else home_dir / ".config" / "herbos-profiles"
    library = cdm_library_path(install_dir)
    if widevine_installed(install_dir):
        local_lib = home_dir / ".local" / "lib"
        try:
            local_lib.mkdir(parents=True, exist_ok=True)
            link = local_lib / "libwidevinecdm.so"
            if link.exists() or link.is_symlink():
                link.unlink()
            link.symlink_to(library)
            _chown_tv_path(local_lib)
            _chown_tv_path(link)
        except OSError as exc:
            logger.warning("Could not link Widevine into %s: %s", local_lib, exc)
    prepared = 0
    for profile_dir in _iter_profile_dirs(root):
        enable_profile_protected_content(profile_dir)
        wire_widevine_into_profile(profile_dir, install_dir)
        prepared += 1
    netflix_dir = root / "netflix"
    if not netflix_dir.exists():
        enable_profile_protected_content(netflix_dir)
        wire_widevine_into_profile(netflix_dir, install_dir)
        prepared += 1
        _chown_tv_path(root)
        _chown_tv_path(netflix_dir)
    return {
        "ok": True,
        "profilesPrepared": prepared,
        "widevineInstalled": widevine_installed(install_dir),
        "path": str(library) if widevine_installed(install_dir) else "",
    }


def ensure_widevine_for_protected_playback(
    *,
    install_dir: Optional[Path] = None,
    chrome_deb: Optional[Path] = None,
    download_url: str = OFFICIAL_CHROME_DEB_URL,
    profiles_root: Optional[Path] = None,
    home: Optional[Path] = None,
) -> Dict[str, Any]:
    """Install Widevine when missing, then enable Chromium protected playback."""
    dest = Path(install_dir) if install_dir is not None else DEFAULT_INSTALL_DIR
    if widevine_installed(dest):
        prepared = prepare_chromium_protected_playback(
            install_dir=dest, profiles_root=profiles_root, home=home
        )
        prepared["message"] = "Widevine is installed and protected content is enabled."
        prepared["ok"] = True
        return prepared
    result = install_widevine_from_chrome(
        install_dir=dest, chrome_deb=chrome_deb, download_url=download_url
    )
    if not result.get("ok"):
        prepare_chromium_protected_playback(
            install_dir=dest, profiles_root=profiles_root, home=home
        )
        return result
    prepared = prepare_chromium_protected_playback(
        install_dir=dest, profiles_root=profiles_root, home=home
    )
    result.update(prepared)
    result["ok"] = True
    result["message"] = "Widevine installed and protected content enabled. Reopen streaming apps."
    return result


def main(argv: Optional[list[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if args == ["--ensure"] or args == []:
        result = ensure_widevine_for_protected_playback()
    elif args == ["--prepare"]:
        result = prepare_chromium_protected_playback()
    else:
        print("Usage: herbos_widevine.py [--ensure|--prepare]", file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
