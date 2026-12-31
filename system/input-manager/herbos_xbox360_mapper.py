#!/usr/bin/env python3
"""Map wired Xbox 360 USB pads to TV remote keyboard keys.

Debian's xpad driver exposes the pad over evdev. Chromium, Kodi, and the
launcher already understand keyboard arrows, so this daemon emits those keys
through uinput instead of adding a Gamepad API path.
"""
from __future__ import annotations

import logging
import os
import select
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

try:
    import evdev
    from evdev import UInput, ecodes
    HAS_EVDEV = True
except ImportError:
    evdev = None
    UInput = None
    ecodes = None
    HAS_EVDEV = False

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [HerbOS-XBOX360] %(levelname)s: %(message)s",
)
logger = logging.getLogger("herbos-xbox360")

VIRTUAL_KEYBOARD_NAME = "HerbOS Xbox 360 Keyboard"
STICK_THRESHOLD = 16000

# Microsoft wired pad plus common wired Xbox 360 clones from the kernel xpad table.
WIRED_XBOX360_IDS: Set[Tuple[str, str]] = {
    ("045e", "028e"),  # Microsoft X-Box 360 pad
    ("045e", "028f"),  # Microsoft X-Box 360 pad v2
    ("046d", "c21d"),  # Logitech F310
    ("046d", "c21e"),  # Logitech F510
    ("0e6f", "0113"),  # Afterglow AX.1
    ("0e6f", "011f"),  # Rock Candy wired
    ("0e6f", "0131"),  # PDP EA Sports
    ("0e6f", "0133"),  # Xbox 360 Wired Controller clone
    ("0e6f", "0147"),  # PDP Marvel
    ("0e6f", "0201"),  # Pelican PL-3601
    ("0e6f", "0213"),  # Afterglow
    ("0e6f", "021f"),  # Rock Candy
    ("0e6f", "0301"),  # Logic3
    ("0e6f", "0413"),  # Afterglow AX.1
    ("0e6f", "0501"),  # PDP Xbox 360
    ("0e6f", "f900"),  # PDP Afterglow AX.1
    ("0f0d", "000c"),  # Hori PadEX Turbo
    ("11c9", "55f0"),  # Nacon GC-100XF
    ("12ab", "0301"),  # PDP Afterglow AX.1
    ("146b", "0601"),  # BigBen Xbox 360
    ("1689", "fd00"),  # Razer Onza TE
    ("1689", "fd01"),  # Razer Onza
    ("1689", "fe00"),  # Razer Sabertooth
    ("1bad", "f016"),  # Mad Catz Xbox 360
    ("1bad", "f021"),  # Mad Catz Ghost Recon
    ("1bad", "f023"),  # MLG Pro Circuit
    ("1bad", "f025"),  # Mad Catz Call of Duty
    ("1bad", "f027"),  # Mad Catz FPS Pro
    ("1bad", "f036"),  # Mad Catz MicroCon
    ("1bad", "f501"),  # HoriPad EX2 Turbo
    ("1bad", "f900"),  # Harmonix Xbox 360
    ("1bad", "f901"),  # GameStop Xbox 360
    ("1bad", "f903"),  # Tron Xbox 360
    ("1bad", "fa01"),  # MadCatz GamePad
    ("1bad", "fd00"),  # Razer Onza TE
    ("1bad", "fd01"),  # Razer Onza
    ("24c6", "5300"),  # PowerA Mini Pro EX
    ("24c6", "5303"),  # Xbox Airflo wired
    ("24c6", "530a"),  # Xbox 360 Pro EX
    ("24c6", "531a"),  # PowerA Pro Ex
    ("24c6", "5397"),  # FUS1ON Tournament
    ("24c6", "5500"),  # Hori EX 2
    ("24c6", "5506"),  # Hori Soulcalibur V
    ("24c6", "5b02"),  # Thrustmaster GPX
    ("24c6", "5d04"),  # Razer Sabertooth
    ("24c6", "fafe"),  # Rock Candy
}

BUTTON_TO_KEY: Dict[str, str] = {
    "BTN_A": "KEY_ENTER",
    "BTN_SOUTH": "KEY_ENTER",
    "BTN_B": "KEY_ESC",
    "BTN_EAST": "KEY_ESC",
    "BTN_MODE": "KEY_HOMEPAGE",
    "BTN_START": "KEY_MENU",
    "BTN_SELECT": "KEY_BACK",
    "BTN_DPAD_UP": "KEY_UP",
    "BTN_DPAD_DOWN": "KEY_DOWN",
    "BTN_DPAD_LEFT": "KEY_LEFT",
    "BTN_DPAD_RIGHT": "KEY_RIGHT",
}

HAT_TO_KEY = {
    ("ABS_HAT0X", -1): "KEY_LEFT",
    ("ABS_HAT0X", 1): "KEY_RIGHT",
    ("ABS_HAT0Y", -1): "KEY_UP",
    ("ABS_HAT0Y", 1): "KEY_DOWN",
}

OUTPUT_KEYS = (
    "KEY_UP", "KEY_DOWN", "KEY_LEFT", "KEY_RIGHT",
    "KEY_ENTER", "KEY_ESC", "KEY_BACK", "KEY_HOMEPAGE", "KEY_MENU",
)


def normalize_usb_id(value: object) -> str:
    if isinstance(value, int):
        return f"{value:04x}"
    text = str(value).strip().lower().replace("0x", "")
    return text.zfill(4)[-4:]


def map_button(name: str) -> Optional[str]:
    return BUTTON_TO_KEY.get(name)


def hat_direction(value: int) -> int:
    if value < 0:
        return -1
    if value > 0:
        return 1
    return 0


def map_hat(axis: str, value: int) -> Optional[str]:
    return HAT_TO_KEY.get((axis, hat_direction(value)))


def stick_axis_direction(value: int, threshold: int = STICK_THRESHOLD) -> int:
    if value <= -threshold:
        return -1
    if value >= threshold:
        return 1
    return 0


def map_stick(x: int, y: int, threshold: int = STICK_THRESHOLD) -> Tuple[Optional[str], Optional[str]]:
    horiz = { -1: "KEY_LEFT", 1: "KEY_RIGHT" }.get(stick_axis_direction(x, threshold))
    vert = { -1: "KEY_UP", 1: "KEY_DOWN" }.get(stick_axis_direction(y, threshold))
    return horiz, vert


def remote_action_for_key(key_name: str) -> Optional[str]:
    return {
        "KEY_UP": "UP",
        "KEY_DOWN": "DOWN",
        "KEY_LEFT": "LEFT",
        "KEY_RIGHT": "RIGHT",
        "KEY_ENTER": "OK",
        "KEY_ESC": "BACK",
        "KEY_BACK": "BACK",
        "KEY_HOMEPAGE": "HOME",
        "KEY_MENU": "MENU",
    }.get(key_name)


def _sysfs_driver_name(event_path: str) -> str:
    node = Path("/sys/class/input") / Path(event_path).name / "device"
    for candidate in (node / "device" / "driver", node / "driver"):
        try:
            return candidate.resolve().name
        except OSError:
            continue
    return ""


def is_xbox360_pad(dev) -> bool:
    name = (getattr(dev, "name", "") or "").strip()
    if name.startswith("HerbOS "):
        return False
    info = getattr(dev, "info", None)
    vendor = normalize_usb_id(getattr(info, "vendor", 0))
    product = normalize_usb_id(getattr(info, "product", 0))
    if (vendor, product) in WIRED_XBOX360_IDS:
        return True
    lowered = name.lower()
    if "xbox 360" in lowered or "x-box 360" in lowered or "x-box360" in lowered:
        return True
    path = getattr(dev, "path", "")
    return bool(path) and _sysfs_driver_name(path) == "xpad"


def discover_xbox360_pads() -> List[Dict[str, object]]:
    if not HAS_EVDEV:
        return []
    pads: List[Dict[str, object]] = []
    for path in evdev.list_devices():
        try:
            dev = evdev.InputDevice(path)
        except OSError:
            continue
        try:
            if not is_xbox360_pad(dev):
                continue
            pads.append({
                "path": path,
                "name": dev.name,
                "phys": dev.phys or "",
                "vendor": normalize_usb_id(dev.info.vendor),
                "product": normalize_usb_id(dev.info.product),
                "connected": True,
            })
        finally:
            try:
                dev.close()
            except Exception:
                pass
    return pads


def _abs_codes(capabilities: dict) -> Set[int]:
    codes: Set[int] = set()
    for item in capabilities.get(getattr(ecodes, "EV_ABS", 3), ()):
        codes.add(item[0] if isinstance(item, tuple) else item)
    return codes


class PadMapper:
    """Translate one pad's evdev events into keyboard press/release pairs."""

    def __init__(self, threshold: int = STICK_THRESHOLD):
        self.threshold = threshold
        self.hat_x = 0
        self.hat_y = 0
        self.stick_x = 0
        self.stick_y = 0
        self.held_buttons: Set[str] = set()

    def _direction_keys(self) -> Set[str]:
        hat_x = hat_direction(self.hat_x)
        hat_y = hat_direction(self.hat_y)
        stick_x = stick_axis_direction(self.stick_x, self.threshold)
        stick_y = stick_axis_direction(self.stick_y, self.threshold)
        dx = hat_x or stick_x
        dy = hat_y or stick_y
        keys: Set[str] = set()
        if dx < 0:
            keys.add("KEY_LEFT")
        elif dx > 0:
            keys.add("KEY_RIGHT")
        if dy < 0:
            keys.add("KEY_UP")
        elif dy > 0:
            keys.add("KEY_DOWN")
        return keys

    def desired_keys(self) -> Set[str]:
        keys = self._direction_keys()
        for button in self.held_buttons:
            mapped = map_button(button)
            if mapped:
                keys.add(mapped)
        return keys

    def apply_named_event(self, event_type: str, name: str, value: int) -> Set[str]:
        if event_type == "EV_KEY":
            if name not in BUTTON_TO_KEY:
                return self.desired_keys()
            if value:
                self.held_buttons.add(name)
            else:
                self.held_buttons.discard(name)
        elif event_type == "EV_ABS":
            if name == "ABS_HAT0X":
                self.hat_x = value
            elif name == "ABS_HAT0Y":
                self.hat_y = value
            elif name == "ABS_X":
                self.stick_x = value
            elif name == "ABS_Y":
                self.stick_y = value
        return self.desired_keys()


class Xbox360Keyboard:
    def __init__(self):
        self.device = None
        self.down: Set[int] = set()

    def open(self) -> None:
        if self.device is not None or not HAS_EVDEV:
            return
        codes = [getattr(ecodes, name) for name in OUTPUT_KEYS]
        try:
            self.device = UInput({ecodes.EV_KEY: codes}, name=VIRTUAL_KEYBOARD_NAME)
        except Exception as exc:
            logger.warning("Unable to create virtual keyboard: %s", exc)
            self.device = None
            return
        time.sleep(0.22)

    def sync_keys(self, key_names: Iterable[str]) -> None:
        if not HAS_EVDEV:
            return
        self.open()
        if self.device is None:
            return
        wanted = {getattr(ecodes, name) for name in key_names}
        for code in sorted(self.down - wanted):
            self.device.write(ecodes.EV_KEY, code, 0)
        for code in sorted(wanted - self.down):
            self.device.write(ecodes.EV_KEY, code, 1)
        if wanted != self.down:
            self.device.syn()
        self.down = wanted

    def release_all(self) -> None:
        self.sync_keys(())

    def close(self) -> None:
        try:
            self.release_all()
        except Exception:
            pass
        if self.device is not None:
            try:
                self.device.close()
            except Exception:
                pass
            self.device = None
        self.down = set()


def _code_name(event_type: int, code: int) -> Optional[str]:
    table = ecodes.bytype.get(event_type, {})
    name = table.get(code)
    if isinstance(name, (list, tuple)):
        for item in name:
            if item in BUTTON_TO_KEY or item in ("ABS_HAT0X", "ABS_HAT0Y", "ABS_X", "ABS_Y"):
                return item
        return name[0] if name else None
    return name


def run() -> None:
    if not HAS_EVDEV:
        logger.error("python3-evdev is required for Xbox 360 mapping")
        while True:
            time.sleep(5)

    keyboard = Xbox360Keyboard()
    pads: Dict[str, object] = {}
    states: Dict[str, PadMapper] = {}
    last_scan = 0.0
    logger.info("Xbox 360 mapper active")
    try:
        while True:
            now = time.monotonic()
            if now - last_scan >= 1.0:
                last_scan = now
                live = set(evdev.list_devices())
                for path in list(pads):
                    if path not in live:
                        try:
                            pads[path].close()
                        except Exception:
                            pass
                        pads.pop(path, None)
                        states.pop(path, None)
                        logger.info("Pad disconnected: %s", path)
                for path in live - pads.keys():
                    try:
                        dev = evdev.InputDevice(path)
                    except OSError:
                        continue
                    if is_xbox360_pad(dev):
                        pads[path] = dev
                        states[path] = PadMapper()
                        logger.info("Mapped pad %s (%s)", dev.name, path)
                    else:
                        dev.close()
                if not pads:
                    keyboard.release_all()
            if not pads:
                time.sleep(0.5)
                continue
            try:
                ready, _, _ = select.select(list(pads.values()), [], [], 0.5)
            except (OSError, ValueError):
                continue
            for dev in ready:
                path = getattr(dev, "path", "")
                state = states.get(path)
                if state is None:
                    continue
                try:
                    for event in dev.read():
                        type_name = ecodes.EV.get(event.type)
                        code_name = _code_name(event.type, event.code)
                        if not type_name or not code_name:
                            continue
                        state.apply_named_event(type_name, code_name, event.value)
                except OSError:
                    try:
                        pads.pop(path).close()
                    except Exception:
                        pads.pop(path, None)
                    states.pop(path, None)
            held = set()
            for state in states.values():
                held |= state.desired_keys()
            keyboard.sync_keys(held)
    finally:
        keyboard.close()
        for dev in pads.values():
            try:
                dev.close()
            except Exception:
                pass


if __name__ == "__main__":
    if os.environ.get("HERBOS_XBOX360_LIST") == "1":
        import json
        print(json.dumps({"pads": discover_xbox360_pads()}, indent=2))
    else:
        run()
