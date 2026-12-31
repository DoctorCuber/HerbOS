import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "system" / "input-manager"))

from herbos_xbox360_mapper import (
    PadMapper,
    WIRED_XBOX360_IDS,
    is_xbox360_pad,
    map_button,
    map_hat,
    map_stick,
    remote_action_for_key,
)


def test_plan_button_map_matches_tv_remote_actions():
    assert remote_action_for_key(map_button("BTN_A")) == "OK"
    assert remote_action_for_key(map_button("BTN_SOUTH")) == "OK"
    assert remote_action_for_key(map_button("BTN_B")) == "BACK"
    assert remote_action_for_key(map_button("BTN_EAST")) == "BACK"
    assert remote_action_for_key(map_button("BTN_MODE")) == "HOME"
    assert remote_action_for_key(map_button("BTN_START")) == "MENU"
    assert remote_action_for_key(map_button("BTN_SELECT")) == "BACK"
    assert map_button("BTN_X") is None


def test_hat_and_left_stick_map_to_arrows():
    assert map_hat("ABS_HAT0X", -1) == "KEY_LEFT"
    assert map_hat("ABS_HAT0X", 1) == "KEY_RIGHT"
    assert map_hat("ABS_HAT0Y", -1) == "KEY_UP"
    assert map_hat("ABS_HAT0Y", 1) == "KEY_DOWN"
    assert map_hat("ABS_HAT0X", 0) is None
    assert map_stick(-20000, 0) == ("KEY_LEFT", None)
    assert map_stick(20000, 0) == ("KEY_RIGHT", None)
    assert map_stick(0, -20000) == (None, "KEY_UP")
    assert map_stick(0, 20000) == (None, "KEY_DOWN")
    assert map_stick(1000, -1000) == (None, None)


def test_pad_mapper_prefers_hat_over_centered_stick_and_releases_keys():
    pad = PadMapper()
    assert pad.apply_named_event("EV_ABS", "ABS_HAT0X", -1) == {"KEY_LEFT"}
    assert pad.apply_named_event("EV_ABS", "ABS_X", 24000) == {"KEY_LEFT"}
    assert pad.apply_named_event("EV_ABS", "ABS_HAT0X", 0) == {"KEY_RIGHT"}
    assert pad.apply_named_event("EV_ABS", "ABS_X", 0) == set()
    assert pad.apply_named_event("EV_KEY", "BTN_A", 1) == {"KEY_ENTER"}
    assert pad.apply_named_event("EV_KEY", "BTN_START", 1) == {"KEY_ENTER", "KEY_MENU"}
    assert pad.apply_named_event("EV_KEY", "BTN_A", 0) == {"KEY_MENU"}
    assert pad.apply_named_event("EV_KEY", "BTN_MODE", 1) == {"KEY_MENU", "KEY_HOMEPAGE"}
    assert pad.apply_named_event("EV_KEY", "BTN_SELECT", 1) == {"KEY_MENU", "KEY_HOMEPAGE", "KEY_BACK"}


def test_wired_microsoft_and_clone_ids_are_recognized():
    assert ("045e", "028e") in WIRED_XBOX360_IDS
    pad = SimpleNamespace(
        name="Microsoft X-Box 360 pad",
        path="/dev/input/event9",
        info=SimpleNamespace(vendor=0x045E, product=0x028E),
    )
    clone = SimpleNamespace(
        name="Generic X-Box pad",
        path="/dev/input/event10",
        info=SimpleNamespace(vendor=0x0E6F, product=0x0113),
    )
    keyboard = SimpleNamespace(
        name="HerbOS Xbox 360 Keyboard",
        path="/dev/input/event11",
        info=SimpleNamespace(vendor=0, product=0),
    )
    remote = SimpleNamespace(
        name="USB TV Remote",
        path="/dev/input/event12",
        info=SimpleNamespace(vendor=0x1234, product=0x0001),
    )
    assert is_xbox360_pad(pad)
    assert is_xbox360_pad(clone)
    assert not is_xbox360_pad(keyboard)
    assert not is_xbox360_pad(remote)


def test_session_loads_xpad_and_udev_covers_microsoft_wired_pad():
    session = (ROOT / "system/wayland/herbos-session.sh").read_text(encoding="utf-8")
    assert "xpad" in session and "joydev" in session
    rules = (ROOT / "system/udev/99-herbos-xbox360.rules").read_text(encoding="utf-8")
    assert 'ATTRS{idVendor}=="045e"' in rules
    assert 'ATTRS{idProduct}=="028e"' in rules
    installer = (ROOT / "system/scripts/herbos-install-confirm.py").read_text(encoding="utf-8")
    assert "ABS_HAT0X" in installer and "BTN_SOUTH" in installer
