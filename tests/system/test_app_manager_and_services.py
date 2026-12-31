import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "system" / "app-adapter"))

from herbos_app_manager import UniversalAppAdapterManager, APP_REGISTRY

def test_all_streaming_and_media_apps_registered():
    required = {
        "youtube", "netflix", "primevideo", "espn", "disneyplus", "hbomax", "hulu", "peacock",
        "jiohotstar", "spotify", "kodi", "plex", "jellyfin", "browser",
    }
    assert required.issubset(set(APP_REGISTRY.keys()))
    assert APP_REGISTRY["espn"]["url"] == "https://www.espn.com/watch/"
    assert APP_REGISTRY["disneyplus"]["url"] == "https://www.disneyplus.com/"
    assert APP_REGISTRY["hbomax"]["url"] == "https://www.max.com/"
    assert APP_REGISTRY["hulu"]["url"] == "https://www.hulu.com/"
    assert APP_REGISTRY["peacock"]["url"] == "https://www.peacocktv.com/"
    for app_id in ("espn", "disneyplus", "hbomax", "hulu", "peacock"):
        assert APP_REGISTRY[app_id]["mode"] == "MODE_3_COMPATIBILITY"

def test_universal_app_adapter_lifecycle_and_runaway_prevention():
    mgr = UniversalAppAdapterManager()
    r1 = mgr.launch_app("youtube", spawn_real_process=False)
    assert r1["ok"] is True
    assert r1["mode"] == "MODE_2_TV_WEB"

    r2 = mgr.launch_app("netflix", spawn_real_process=False)
    assert r2["ok"] is True
    assert r2["mode"] == "MODE_3_COMPATIBILITY"

    r3 = mgr.launch_app("kodi", spawn_real_process=False)
    assert r3["ok"] is True
    assert r3["mode"] == "MODE_1_NATIVE"

    # Launching a 4th app enforces max_background_apps=3 to prevent runaway Chromium processes
    r4 = mgr.launch_app("spotify", spawn_real_process=False)
    assert r4["ok"] is True
    running = mgr.list_running_apps()
    assert len(running) <= 3

    close_res = mgr.close_app("spotify")
    assert close_res["ok"] is True

def test_systemd_services_kodi_xml_and_chromium_extension():
    for svc in ["herbos-backend.service", "herbos-input.service", "herbos-keyboard.service", "herbos-xbox360.service", "herbos-kiosk.service", "herbos-watchdog.service"]:
        p = ROOT / "system" / "services" / svc
        assert p.exists(), f"Missing systemd unit {svc}"
        content = p.read_text()
        assert "[Unit]" in content and "[Service]" in content and "Restart=always" in content

    # Verify Kodi keymap XML is well-formed
    kodi_keymap = ROOT / "system" / "configuration" / "kodi" / "userdata" / "keymaps" / "herbos_remote.xml"
    tree = ET.parse(kodi_keymap)
    assert tree.getroot().tag == "keymap"

    # Verify Chromium companion extension manifest
    ext_manifest = ROOT / "system" / "app-adapter" / "chromium-tv-extension" / "manifest.json"
    data = json.loads(ext_manifest.read_text())
    assert data["manifest_version"] == 3


def test_wallpaper_and_screensaver_settings_persistence(tmp_path):
    """Backend persists Light/Dark wallpaper selection and screensaver timeout across restarts."""
    from herbos_app_manager import UniversalAppAdapterManager
    state_file = tmp_path / "state.json"
    m1 = UniversalAppAdapterManager()
    m1.state_path = state_file
    res = m1.update_display_settings(
        theme="dark",
        wallpaper_light="light-nord",
        wallpaper_dark="dark-tokyo",
        screensaver_timeout_seconds=120,
    )
    assert res["theme"] == "dark"
    assert res["wallpaperLight"] == "light-nord"
    assert res["wallpaperDark"] == "dark-tokyo"
    assert res["screensaverEnabled"] is True
    assert res["screensaverTimeoutSeconds"] == 120

    # Reload from disk -> values must persist cleanly
    m2 = UniversalAppAdapterManager()
    m2.state_path = state_file
    m2._load_state()
    assert m2.theme == "dark"
    assert m2.wallpaper_light == "light-nord"
    assert m2.wallpaper_dark == "dark-tokyo"
    assert m2.screensaver_enabled is True
    assert m2.screensaver_timeout_seconds == 120

    # Setting timeout to 0 disables screensaver cleanly
    res_off = m2.update_display_settings(screensaver_timeout_seconds=0)
    assert res_off["screensaverEnabled"] is False
    assert res_off["screensaverTimeoutSeconds"] == 0


def test_cec_key_mapper_and_night_schedule():
    """Verify HDMI-CEC TV remote parsing/debouncing and Custom + Solar Night Mode schedule math."""
    import datetime, sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "system" / "input-manager"))
    from herbos_cec_daemon import CECKeyMapper
    from herbos_hardware_control import evaluate_night_schedule

    mapper = CECKeyMapper(debounce_ms=150)
    ev1 = mapper.parse_line("DEBUG: key pressed: up (1)", now_ms=1000.0)
    assert ev1 and ev1["action"] == "UP" and ev1["deviceName"] == "HDMI-CEC TV Remote"
    # Duplicate within 150ms is debounced
    assert mapper.parse_line("DEBUG: key pressed: up (1)", now_ms=1050.0) is None
    ev2 = mapper.parse_line("DEBUG: key pressed: root menu (9)", now_ms=1200.0)
    assert ev2 and ev2["action"] == "HOME"
    ev3 = mapper.parse_line("DEBUG: key pressed: volume up (41)", now_ms=1300.0)
    assert ev3 and ev3["action"] == "VOL_UP"

    tz = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    night_dt = datetime.datetime(2026, 12, 2, 22, 30, tzinfo=tz)
    early_dt = datetime.datetime(2026, 12, 2, 3, 15, tzinfo=tz)
    day_dt = datetime.datetime(2026, 12, 2, 13, 0, tzinfo=tz)

    assert evaluate_night_schedule("custom", "19:00", "07:00", now=night_dt)["resolvedTheme"] == "dark"
    assert evaluate_night_schedule("custom", "19:00", "07:00", now=early_dt)["resolvedTheme"] == "dark"
    assert evaluate_night_schedule("custom", "19:00", "07:00", now=day_dt)["resolvedTheme"] == "light"

    solar_night = evaluate_night_schedule("solar", now=night_dt)
    solar_day = evaluate_night_schedule("solar", now=day_dt)
    assert solar_night["resolvedTheme"] == "dark"
    assert solar_day["resolvedTheme"] == "light"
    assert ":" in solar_day["sunriseTime"] and ":" in solar_day["sunsetTime"]


def test_hardware_brightness_cec_and_auto_night_persistence(tmp_path):
    """Verify brightness clamping (20-100%), CEC toggles, and Auto Night schedule persist across restarts."""
    import datetime
    from herbos_app_manager import UniversalAppAdapterManager

    state_file = tmp_path / "state.json"
    m1 = UniversalAppAdapterManager()
    m1.state_path = state_file

    m1.update_display_settings(
        theme_mode="auto",
        night_schedule_type="custom",
        night_start_time="19:00",
        night_end_time="07:00",
    )
    b = m1.set_brightness(percent=5)  # must clamp to safe minimum 20%
    assert b["brightnessPercent"] == 20
    b2 = m1.set_brightness(delta=35)
    assert b2["brightnessPercent"] == 55
    m1.update_cec_settings(cec_enabled=True, cec_auto_power_on=False, cec_auto_standby=True, cec_volume_control=True)

    # Verify auto-night switches theme cleanly between night and day timestamps
    tz = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
    m1.apply_auto_night_schedule(now=datetime.datetime(2026, 12, 2, 21, 0, tzinfo=tz))
    assert m1.theme == "dark"
    changed, _ = m1.apply_auto_night_schedule(now=datetime.datetime(2026, 12, 2, 11, 0, tzinfo=tz))
    assert changed is True and m1.theme == "light"

    m2 = UniversalAppAdapterManager()
    m2.state_path = state_file
    m2._load_state()
    assert m2.theme_mode == "auto"
    assert m2.night_start_time == "19:00"
    assert m2.night_end_time == "07:00"
    assert m2.brightness_percent == 55
    assert m2.cec_auto_power_on is False
    assert m2.cec_auto_standby is True
    assert m2.cec_volume_control is True


def test_volume_uses_pipewire_and_full_scale_hardware_mixer():
    root = Path(__file__).resolve().parents[2]
    src = (root / "system/app-adapter/herbos_app_manager.py").read_text(encoding="utf-8")
    assert "_raise_hardware_playback_volume" in src
    assert 'sset", control, "100%", "unmute"' in src
    assert 'sset", "Master", f"{clamped}%"' not in src
    assert "live_after = self._read_live_system_volume()" in src


def test_ota_ui_cache_bust_headers_and_launcher_script():
    """Ensure OTA UI updates reflect immediately without stale Chromium disk cache."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    am_src = (root / "system/app-adapter/herbos_app_manager.py").read_text(encoding="utf-8")
    assert "no_cache_middleware" in am_src
    assert "no-store, no-cache, must-revalidate" in am_src

    launch_src = (root / "system/scripts/herbos-launch-app").read_text(encoding="utf-8")
    assert ".herbos-ui-ver" in launch_src
    assert "?v=${OS_VER}" in launch_src

    apply_src = (root / "system/scripts/herbos-ota-apply").read_text(encoding="utf-8")
    assert "Prune stale hashed launcher JS/CSS assets" in apply_src
    assert "daemon-reload" in apply_src
