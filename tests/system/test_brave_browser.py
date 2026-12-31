from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_browser_launches_brave_while_streaming_apps_stay_on_chromium():
    launch = (REPO_ROOT / "system/scripts/herbos-launch-app").read_text(encoding="utf-8")
    assert 'BROWSER_BIN="/usr/bin/chromium"' in launch
    assert 'if [ "${PROFILE_SLUG}" = browser ]; then' in launch
    assert "/usr/bin/brave-browser" in launch
    assert "--load-extension=${EXTENSIONS}" in launch
    assert "--user-data-dir=${USER_DATA_DIR}" in launch
    assert '"--start-maximized"' in launch
    assert '"--kiosk"' in launch
    for app_id in ("youtube", "netflix", "espn", "disneyplus", "hbomax", "hulu", "peacock"):
        assert f"    {app_id})" in launch
    assert "    launcher|*)" in launch
    assert "/opt/brave.com/brave/brave" in launch
    stop = (REPO_ROOT / "system/scripts/herbos-graceful-browser-stop").read_text(encoding="utf-8")
    assert '"brave" not in exe' in stop
    watchdog = (REPO_ROOT / "system/scripts/herbos-watchdog.sh").read_text(encoding="utf-8")
    assert "chromium|brave" in watchdog
    labwc = (REPO_ROOT / "system/wayland/labwc-rc.xml").read_text(encoding="utf-8")
    assert 'identifier="brave*"' in labwc
    packages = (REPO_ROOT / "installer/package-lists/herbos.list.chroot").read_text(encoding="utf-8").splitlines()
    assert "chromium" in packages
    assert "brave-browser" in packages
    assert (REPO_ROOT / "installer/archives/brave-browser-archive-keyring.gpg").stat().st_size > 0
    sources = (REPO_ROOT / "installer/archives/brave-browser.sources").read_text(encoding="utf-8")
    assert "brave-browser-apt-release.s3.brave.com" in sources
    iso = (REPO_ROOT / "scripts/build-stable-iso.sh").read_text(encoding="utf-8")
    assert "install-brave.sh" in iso
    installer = (REPO_ROOT / "scripts/install-brave.sh").read_text(encoding="utf-8")
    assert 'chroot "${TARGET_ROOT}" /usr/bin/test -x /usr/bin/brave-browser' in installer
    deps = (REPO_ROOT / "scripts/install-dependencies.sh").read_text(encoding="utf-8")
    assert "install-brave.sh" in deps
    assert "chromium" in deps
