"""Saved Wi-Fi failover, Tailscale Settings login, and physical keyboard detection."""
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "system" / "app-adapter"))

from herbos_input_devices import classify_input_devices
from herbos_tailscale import AUTH_URL_RE
from herbos_wifi import connect_wifi, forget_wifi, list_saved_wifi, reconnect_best_network, remember_wifi


def test_saved_wifi_reconnects_without_asking_for_the_password(monkeypatch):
    calls = []

    def fake_nmcli(args, timeout=12.0):
        calls.append(args)
        class Result:
            returncode = 0
            stdout = ""
            stderr = ""
        result = Result()
        if "NAME,UUID,TYPE,AUTOCONNECT,DEVICE" in args:
            result.stdout = "Home:uuid-home:802-11-wireless:yes:\n"
        elif args[:2] == ["-g", "802-11-wireless.ssid"]:
            result.stdout = "Home\n"
        return result

    monkeypatch.setattr("herbos_wifi.shutil.which", lambda name: "/usr/bin/nmcli")
    monkeypatch.setattr("herbos_wifi._nmcli", fake_nmcli)
    saved = list_saved_wifi()
    assert saved[0]["ssid"] == "Home"
    result = connect_wifi("Home")
    assert result["ok"] is True
    assert ["connection", "up", "uuid-home"] in calls
    remember_wifi("Home")
    assert any(args[:3] == ["connection", "modify", "uuid-home"] for args in calls)
    forgotten = forget_wifi("Home")
    assert forgotten["ok"] is True


def test_reconnect_joins_the_strongest_saved_network(monkeypatch):
    def fake_nmcli(args, timeout=12.0):
        class Result:
            returncode = 0
            stdout = ""
            stderr = ""
        result = Result()
        if "DEVICE,TYPE,STATE,CONNECTION" in args:
            result.stdout = "wlan0:wifi:disconnected:\neth0:ethernet:unavailable:\n"
        elif "NAME,UUID,TYPE,AUTOCONNECT,DEVICE" in args:
            result.stdout = "Cafe:uuid-cafe:802-11-wireless:yes:\nHome:uuid-home:802-11-wireless:yes:\n"
        elif args[:2] == ["-g", "802-11-wireless.ssid"]:
            result.stdout = "Cafe\n" if args[-1] == "uuid-cafe" else "Home\n"
        elif "SSID,SIGNAL,ACTIVE" in args:
            result.stdout = "Home:80:\nCafe:40:\n"
        return result

    monkeypatch.setattr("herbos_wifi.shutil.which", lambda name: "/usr/bin/nmcli")
    monkeypatch.setattr("herbos_wifi._nmcli", fake_nmcli)
    result = reconnect_best_network()
    assert result["ok"] is True
    assert "Home" in result["message"]


def test_physical_keyboard_and_mouse_are_detected_separately_from_remotes():
    sample = """
I: Bus=0003
N: Name="USB Keyboard"
H: Handlers=sysrq kbd event2
B: EV=120013
B: KEY=1000000000007 ff800000000007ff febeffdfffefffff fffffffffffffffe
B: REL=0

I: Bus=0003
N: Name="USB Mouse"
H: Handlers=mouse0 event3
B: EV=17
B: KEY=70000 0 0 0 0
B: REL=3

I: Bus=0003
N: Name="TV Remote"
H: Handlers=kbd event4
B: EV=100013
B: KEY=10000000000000 0 0 0
B: REL=0
"""
    status = classify_input_devices(sample)
    assert status["physicalKeyboard"] is True
    assert status["mouse"] is True
    assert "USB Keyboard" in status["keyboards"]
    assert "TV Remote" not in status["keyboards"]


def test_tailscale_login_url_and_settings_wiring():
    assert AUTH_URL_RE.search("To authenticate, visit:\nhttps://login.tailscale.com/a/abc123\n")
    settings = (REPO_ROOT / "launcher/src/settings/SettingsScreen.tsx").read_text(encoding="utf-8")
    assert "Log in to Tailscale" in settings
    assert "settings-tailscale-card" in settings
    iso = (REPO_ROOT / "scripts/build-stable-iso.sh").read_text(encoding="utf-8")
    assert "install-tailscale.sh" in iso
    watchdog = (REPO_ROOT / "system/scripts/herbos-watchdog.sh").read_text(encoding="utf-8")
    assert "herbos_wifi.py --reconnect" in watchdog
    app = (REPO_ROOT / "launcher/src/App.tsx").read_text(encoding="utf-8")
    assert "HardwareTextEntry" in app
    assert "shouldShowOnScreenKeyboard" in app
