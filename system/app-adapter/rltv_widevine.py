#!/usr/bin/env python3
"""Install Google's Widevine CDM into Chromium from the official Chrome .deb.

The RLTV ISO does not ship the CDM. This helper downloads Chrome, extracts only
WidevineCdm, and copies that directory to /usr/lib/chromium/WidevineCdm. Chrome
itself is never installed.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tarfile
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger("rltv-widevine")

OFFICIAL_CHROME_DEB_URL = "https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb"
ALLOWED_DOWNLOAD_HOSTS = frozenset({"dl.google.com"})
CHROME_CDM_PREFIX = "opt/google/chrome/WidevineCdm"
DEFAULT_INSTALL_DIR = Path("/usr/lib/chromium/WidevineCdm")
CDM_LIBRARY_REL = Path("_platform_specific/linux_x64/libwidevinecdm.so")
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
    request = urllib.request.Request(url, headers={"User-Agent": "RLTV-OS-Widevine-Installer"})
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
        with tempfile.TemporaryDirectory(prefix="rltv-widevine-") as tmp:
            work = Path(tmp)
            if chrome_deb is None:
                deb_path = download_official_chrome_deb(work / "google-chrome-stable_current_amd64.deb", download_url)
            else:
                deb_path = Path(chrome_deb)
            cdm_dir = extract_widevine_from_deb(deb_path, work)
            installed = install_cdm_tree(cdm_dir, dest)
            library = validate_widevine_tree(installed)
            logger.info("Installed Widevine CDM at %s", installed)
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
