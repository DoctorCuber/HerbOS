#!/usr/bin/env python3
"""Detect physical USB keyboards and mice separately from TV remotes."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List


KEY_A = 30
KEY_Z = 44
KEY_LEFTSHIFT = 42
BTN_LEFT = 272
REL_X = 0
REL_Y = 1


def _bitmap_has(bitmap: str, code: int) -> bool:
    parts = [part for part in bitmap.split() if part]
    if not parts:
        return False
    # /proc bitmaps are printed most-significant word first.
    words = list(reversed(parts))
    word_index = code // 64
    if word_index >= len(words):
        # 32-bit kernels print 32-bit words.
        words32 = list(reversed(parts))
        word_index = code // 32
        if word_index >= len(words32):
            return False
        try:
            value = int(words32[word_index], 16)
        except ValueError:
            return False
        return bool(value & (1 << (code % 32)))
    try:
        value = int(words[word_index], 16)
    except ValueError:
        return False
    return bool(value & (1 << (code % 64)))


def _parse_devices(text: str) -> List[Dict[str, Any]]:
    devices: List[Dict[str, Any]] = []
    current: Dict[str, Any] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            if current:
                devices.append(current)
                current = {}
            continue
        if line.startswith("N: Name="):
            current["name"] = line.split("=", 1)[1].strip().strip('"')
        elif line.startswith("H: Handlers="):
            current["handlers"] = line.split("=", 1)[1].strip()
        elif line.startswith("B: KEY="):
            current["key"] = line.split("=", 1)[1].strip()
        elif line.startswith("B: REL="):
            current["rel"] = line.split("=", 1)[1].strip()
        elif line.startswith("B: EV="):
            current["ev"] = line.split("=", 1)[1].strip()
    if current:
        devices.append(current)
    return devices


def classify_input_devices(proc_text: str | None = None) -> Dict[str, Any]:
    text = proc_text if proc_text is not None else Path("/proc/bus/input/devices").read_text(encoding="utf-8", errors="ignore")
    keyboards: List[str] = []
    mice: List[str] = []
    for device in _parse_devices(text):
        name = str(device.get("name") or "Unknown")
        handlers = str(device.get("handlers") or "")
        key_bits = str(device.get("key") or "")
        rel_bits = str(device.get("rel") or "")
        is_keyboard = (
            "kbd" in handlers.split()
            and _bitmap_has(key_bits, KEY_A)
            and _bitmap_has(key_bits, KEY_Z)
            and _bitmap_has(key_bits, KEY_LEFTSHIFT)
        )
        is_mouse = "mouse" in handlers or (
            _bitmap_has(rel_bits, REL_X) and _bitmap_has(rel_bits, REL_Y) and _bitmap_has(key_bits, BTN_LEFT)
        )
        if is_keyboard:
            keyboards.append(name)
        if is_mouse:
            mice.append(name)
    return {
        "physicalKeyboard": bool(keyboards),
        "mouse": bool(mice),
        "keyboards": keyboards,
        "mice": mice,
    }
