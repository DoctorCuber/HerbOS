"""Widevine Settings installer: extract only WidevineCdm and keep the ISO CDM-free."""
import asyncio
import stat
import subprocess
import sys
from pathlib import Path

from aiohttp.test_utils import TestClient, TestServer

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "system" / "app-adapter"))

from herbos_database import HerbOSDatabase
from herbos_streaming_engine import StreamingEngine, detect_widevine_cdm
from herbos_widevine import (
    DEFAULT_INSTALL_DIR,
    OFFICIAL_CHROME_DEB_URL,
    WidevineInstallError,
    enable_profile_protected_content,
    ensure_widevine_for_protected_playback,
    extract_widevine_from_deb,
    install_widevine_from_chrome,
    prepare_chromium_protected_playback,
)


def _minimal_x86_64_elf(size: int = 2048) -> bytes:
    header = bytearray(64)
    header[0:4] = b"\x7fELF"
    header[4] = 2  # ELFCLASS64
    header[5] = 1  # little endian
    header[6] = 1
    header[16:18] = (3).to_bytes(2, "little")  # ET_DYN
    header[18:20] = (62).to_bytes(2, "little")  # EM_X86_64
    header[20:24] = (1).to_bytes(4, "little")
    return bytes(header) + b"\0" * max(0, size - 64)


def _write_fake_chrome_deb(tmp_path: Path, *, include_cdm: bool = True, include_chrome_binary: bool = True) -> Path:
    pkg = tmp_path / "pkg"
    (pkg / "DEBIAN").mkdir(parents=True)
    (pkg / "DEBIAN" / "control").write_text(
        "Package: google-chrome-stable\nVersion: 1.0\nArchitecture: amd64\nMaintainer: HerbOS Test\nDescription: fake chrome\n",
        encoding="utf-8",
    )
    if include_chrome_binary:
        chrome = pkg / "opt/google/chrome/chrome"
        chrome.parent.mkdir(parents=True, exist_ok=True)
        chrome.write_bytes(b"not-a-browser")
        (pkg / "opt/google/chrome/chrome-sandbox").write_bytes(b"sandbox")
    if include_cdm:
        so = pkg / "opt/google/chrome/WidevineCdm/_platform_specific/linux_x64/libwidevinecdm.so"
        so.parent.mkdir(parents=True, exist_ok=True)
        so.write_bytes(_minimal_x86_64_elf())
        so.chmod(so.stat().st_mode | stat.S_IEXEC)
        (pkg / "opt/google/chrome/WidevineCdm/manifest.json").write_text('{"version":"4.10.0.0"}', encoding="utf-8")
        (pkg / "opt/google/chrome/WidevineCdm/LICENSE").write_text("Widevine license placeholder\n", encoding="utf-8")
    deb = tmp_path / "google-chrome-stable_current_amd64.deb"
    subprocess.run(["dpkg-deb", "--build", str(pkg), str(deb)], check=True, capture_output=True)
    return deb


def test_official_download_url_is_google_chrome_stable():
    assert OFFICIAL_CHROME_DEB_URL == "https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb"
    assert DEFAULT_INSTALL_DIR == Path("/usr/lib/chromium/WidevineCdm")


def test_extract_copies_only_widevine_cdm(tmp_path: Path):
    deb = _write_fake_chrome_deb(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    cdm = extract_widevine_from_deb(deb, work)
    assert (cdm / "_platform_specific/linux_x64/libwidevinecdm.so").is_file()
    extracted_files = [p.relative_to(work / "extract").as_posix() for p in (work / "extract").rglob("*") if p.is_file()]
    assert extracted_files
    assert all(path.startswith("opt/google/chrome/WidevineCdm/") for path in extracted_files)
    assert not (work / "extract/opt/google/chrome/chrome").exists()


def test_extract_rejects_package_without_widevine(tmp_path: Path):
    deb = _write_fake_chrome_deb(tmp_path, include_cdm=False)
    work = tmp_path / "work"
    work.mkdir()
    try:
        extract_widevine_from_deb(deb, work)
        raise AssertionError("expected missing WidevineCdm to fail")
    except WidevineInstallError as exc:
        assert "WidevineCdm" in str(exc)


def test_install_from_local_deb_writes_chromium_layout(tmp_path: Path):
    deb = _write_fake_chrome_deb(tmp_path)
    dest = tmp_path / "usr/lib/chromium/WidevineCdm"
    result = install_widevine_from_chrome(install_dir=dest, chrome_deb=deb)
    assert result["ok"] is True
    library = dest / "_platform_specific/linux_x64/libwidevinecdm.so"
    assert library.is_file()
    assert not (tmp_path / "usr/lib/chromium/chrome").exists()
    assert oct(library.stat().st_mode & 0o777) == "0o755"


def test_install_refuses_non_google_download_url(tmp_path: Path):
    dest = tmp_path / "WidevineCdm"
    result = install_widevine_from_chrome(install_dir=dest, download_url="https://example.com/chrome.deb")
    assert result["ok"] is False
    assert "official" in result["message"].lower()
    assert not dest.exists()


def test_streaming_engine_reports_widevine_status(tmp_path: Path):
    db = HerbOSDatabase(db_path=tmp_path / "herbos.db")
    engine = StreamingEngine(db, profiles_root=tmp_path / "profiles")
    status = engine.get_widevine_status()
    probed = detect_widevine_cdm()
    assert status["available"] == probed["available"]
    assert "securityLevelNote" in status
    diag = engine.run_service_diagnostics("netflix")
    assert diag["widevine"]["available"] == status["available"]


def test_iso_build_still_strips_widevine_and_launch_wires_install_path():
    iso = (REPO_ROOT / "scripts/build-stable-iso.sh").read_text(encoding="utf-8")
    assert 'rm -rf "$root/tmp/rinix" "$root/var/lib/herbos/ota/.kodi" "$root/usr/lib/chromium/WidevineCdm"' in iso
    assert "*widevinecdm*" in iso
    launch = (REPO_ROOT / "system/scripts/herbos-launch-app").read_text(encoding="utf-8")
    assert "if [ -d /usr/lib/chromium/WidevineCdm ]; then" in launch
    assert "protected_media_identifier" in launch
    installer = (REPO_ROOT / "system/app-adapter/herbos_widevine.py").read_text(encoding="utf-8")
    assert "google-chrome-stable_current_amd64.deb" in installer
    assert "/usr/lib/chromium/WidevineCdm" in installer
    repo_hits = [
        path for path in list(REPO_ROOT.rglob("*widevinecdm*")) + list(REPO_ROOT.rglob("*WidevineCdm*"))
        if "dist/" not in path.as_posix()
    ]
    assert repo_hits == []


def test_future_isos_enable_chromium_protected_content():
    import json

    drm = json.loads((REPO_ROOT / "system/configuration/herbos-drm.json").read_text(encoding="utf-8"))
    assert drm["DefaultProtectedMediaIdentifierSetting"] == 1
    assert "https://*.netflix.com" in drm["ProtectedMediaIdentifierAllowedForUrls"]
    configure = (REPO_ROOT / "scripts/configure-system.sh").read_text(encoding="utf-8")
    assert "etc/chromium/policies/managed" in configure
    assert "herbos-drm.json" in configure
    assert "chromium-master-preferences.json" in configure
    assert "herbos-widevine.service" in configure
    session = (REPO_ROOT / "system/wayland/herbos-session.sh").read_text(encoding="utf-8")
    assert "herbos_widevine.py --ensure" in session
    unit = (REPO_ROOT / "system/services/herbos-widevine.service").read_text(encoding="utf-8")
    assert "herbos_widevine.py --ensure" in unit
    ota = (REPO_ROOT / "scripts/build-beta-ota.py").read_text(encoding="utf-8")
    assert "herbos-drm.json" in ota
    assert "herbos-widevine.service" in ota


def test_prepare_enables_protected_content_without_wiping_profile(tmp_path: Path):
    import json

    profiles = tmp_path / "profiles"
    netflix = profiles / "netflix"
    prefs = netflix / "Default" / "Preferences"
    prefs.parent.mkdir(parents=True)
    prefs.write_text(json.dumps({"profile": {"exit_type": "Normal"}, "keep": "login"}), encoding="utf-8")
    enable_profile_protected_content(netflix)
    saved = json.loads(prefs.read_text(encoding="utf-8"))
    assert saved["keep"] == "login"
    assert saved["profile"]["exit_type"] == "Normal"
    assert saved["profile"]["default_content_setting_values"]["protected_media_identifier"] == 1

    dest = tmp_path / "usr/lib/chromium/WidevineCdm"
    deb = _write_fake_chrome_deb(tmp_path)
    result = ensure_widevine_for_protected_playback(
        install_dir=dest,
        chrome_deb=deb,
        profiles_root=profiles,
        home=tmp_path / "home",
    )
    assert result["ok"] is True
    assert (dest / "_platform_specific/linux_x64/libwidevinecdm.so").is_file()
    hint = json.loads((netflix / "WidevineCdm" / "latest-component-updated-widevine-cdm").read_text(encoding="utf-8"))
    assert hint["Path"] == str(dest)
    prepared = prepare_chromium_protected_playback(
        install_dir=dest, profiles_root=profiles, home=tmp_path / "home"
    )
    assert prepared["widevineInstalled"] is True


def test_widevine_status_and_install_api(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HERBOS_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("HERBOS_PROFILES_ROOT", str(tmp_path / "profiles"))
    monkeypatch.setenv("HERBOS_DB_PATH", str(tmp_path / "herbos.db"))

    import herbos_app_manager as app_mgr_mod
    import herbos_v11_routes as routes_mod
    from herbos_home_assistant import HomeAssistantClient

    monkeypatch.setattr(routes_mod, "HerbOSDatabase", lambda: HerbOSDatabase(db_path=tmp_path / "herbos.db"))
    monkeypatch.setattr(routes_mod, "HomeAssistantClient", lambda: HomeAssistantClient(secret_path=tmp_path / "ha.json"))

    async def _run():
        app = app_mgr_mod.create_app()
        streaming = app["herbos_v11"]["streaming"]
        monkeypatch.setattr(
            streaming,
            "install_widevine",
            lambda: {
                "ok": True,
                "message": "Widevine installed. Reopen streaming apps to play protected video.",
                "widevine": {"available": True, "path": "/usr/lib/chromium/WidevineCdm/_platform_specific/linux_x64/libwidevinecdm.so"},
            },
        )
        async with TestClient(TestServer(app)) as client:
            status = await client.get("/api/streaming/widevine")
            assert status.status == 200
            body = await status.json()
            assert "available" in body
            install = await client.post("/api/streaming/widevine/install", json={})
            assert install.status == 200
            installed = await install.json()
            assert installed["ok"] is True
            diag = await client.get("/api/streaming/diagnostics/netflix")
            assert diag.status == 200
            netflix = await diag.json()
            assert "widevine" in netflix

    asyncio.run(_run())
