#!/usr/bin/env python3
"""Remember Wi-Fi passwords and fail over to another saved network."""

from __future__ import annotations

import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional


def _nmcli(args: List[str], timeout: float = 12.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["nmcli", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _split_nmcli(line: str) -> List[str]:
    parts: List[str] = []
    current: List[str] = []
    escaped = False
    for char in line:
        if escaped:
            current.append(char)
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == ":":
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    parts.append("".join(current))
    return parts


def list_saved_wifi() -> List[Dict[str, Any]]:
    if not shutil.which("nmcli"):
        return []
    out = _nmcli(["-t", "-f", "NAME,UUID,TYPE,AUTOCONNECT,DEVICE", "connection", "show"])
    saved: List[Dict[str, Any]] = []
    for line in out.stdout.splitlines():
        parts = _split_nmcli(line)
        if len(parts) < 5 or parts[2] not in {"802-11-wireless", "wifi"}:
            continue
        uuid = parts[1]
        ssid = _nmcli(["-g", "802-11-wireless.ssid", "connection", "show", uuid]).stdout.strip() or parts[0]
        saved.append({
            "ssid": ssid,
            "name": parts[0],
            "uuid": uuid,
            "autoconnect": parts[3].strip().lower() in {"yes", "true", "1"},
            "active": bool(parts[4].strip()),
        })
    return saved


def saved_wifi_ssids() -> set[str]:
    return {str(item["ssid"]) for item in list_saved_wifi() if item.get("ssid")}


def _connection_uuid_for_ssid(ssid: str) -> Optional[str]:
    for item in list_saved_wifi():
        if item.get("ssid") == ssid or item.get("name") == ssid:
            return str(item["uuid"])
    return None


def remember_wifi(ssid: str) -> None:
    uuid = _connection_uuid_for_ssid(ssid)
    if not uuid:
        return
    _nmcli([
        "connection", "modify", uuid,
        "connection.autoconnect", "yes",
        "connection.autoconnect-priority", "10",
        "802-11-wireless-security.psk-flags", "0",
    ])


def connect_wifi(ssid: str, password: str = "") -> Dict[str, Any]:
    if not shutil.which("nmcli"):
        return {"ok": False, "message": "NetworkManager (nmcli) is not available."}
    ssid = (ssid or "").strip()
    if not ssid:
        return {"ok": False, "message": "Choose a Wi-Fi network first."}

    saved_uuid = _connection_uuid_for_ssid(ssid)
    if saved_uuid and not password:
        res = _nmcli(["connection", "up", saved_uuid], timeout=20.0)
        if res.returncode == 0:
            remember_wifi(ssid)
            return {"ok": True, "message": f"Connected to saved network {ssid}", "saved": True}
        return {"ok": False, "message": (res.stderr or res.stdout or "Could not join the saved network.").strip()}

    cmd = ["dev", "wifi", "connect", ssid]
    if password:
        cmd.extend(["password", password])
    res = _nmcli(cmd, timeout=20.0)
    if res.returncode != 0:
        return {"ok": False, "message": (res.stderr or res.stdout or "Connection failed").strip()}
    remember_wifi(ssid)
    return {"ok": True, "message": f"Connected to {ssid}. This network is saved.", "saved": True}


def forget_wifi(ssid: str) -> Dict[str, Any]:
    uuid = _connection_uuid_for_ssid(ssid)
    if not uuid:
        return {"ok": False, "message": f"{ssid} is not a saved network."}
    res = _nmcli(["connection", "delete", uuid])
    if res.returncode != 0:
        return {"ok": False, "message": (res.stderr or res.stdout or "Could not forget that network.").strip()}
    return {"ok": True, "message": f"Forgot {ssid}."}


def _device_rows() -> List[Dict[str, str]]:
    out = _nmcli(["-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "dev"])
    rows = []
    for line in out.stdout.splitlines():
        parts = _split_nmcli(line)
        if len(parts) >= 4:
            rows.append({"device": parts[0], "type": parts[1], "state": parts[2], "connection": parts[3]})
    return rows


def _visible_wifi() -> List[Dict[str, Any]]:
    _nmcli(["radio", "wifi", "on"], timeout=3.0)
    out = _nmcli(["-t", "-f", "SSID,SIGNAL,ACTIVE", "dev", "wifi", "list", "--rescan", "auto"], timeout=10.0)
    networks = []
    seen = set()
    for line in out.stdout.splitlines():
        parts = _split_nmcli(line)
        if len(parts) < 3:
            continue
        ssid = parts[0].strip()
        if not ssid or ssid in seen:
            continue
        seen.add(ssid)
        try:
            signal = int(parts[1])
        except ValueError:
            signal = 0
        networks.append({"ssid": ssid, "signal": signal, "connected": parts[2].strip().lower() == "yes"})
    networks.sort(key=lambda item: -int(item["signal"]))
    return networks


def reconnect_best_network() -> Dict[str, Any]:
    """Keep Ethernet when it is up, otherwise join the strongest saved Wi-Fi."""
    if not shutil.which("nmcli"):
        return {"ok": False, "message": "NetworkManager (nmcli) is not available."}

    _nmcli(["networking", "on"], timeout=3.0)
    rows = _device_rows()
    ethernet_up = any(row["type"] == "ethernet" and row["state"].startswith("connected") for row in rows)
    wifi_up = any(row["type"] == "wifi" and row["state"].startswith("connected") for row in rows)
    if ethernet_up or wifi_up:
        return {"ok": True, "message": "A network connection is already active.", "changed": False}

    for row in rows:
        if row["type"] == "ethernet" and row["state"] in {"disconnected", "unavailable"}:
            _nmcli(["dev", "connect", row["device"]], timeout=8.0)
    rows = _device_rows()
    if any(row["type"] == "ethernet" and row["state"].startswith("connected") for row in rows):
        return {"ok": True, "message": "Reconnected Ethernet.", "changed": True}

    saved = {item["ssid"]: item for item in list_saved_wifi()}
    for network in _visible_wifi():
        item = saved.get(network["ssid"])
        if not item:
            continue
        res = _nmcli(["connection", "up", str(item["uuid"])], timeout=20.0)
        if res.returncode == 0:
            return {"ok": True, "message": f"Reconnected to saved network {network['ssid']}.", "changed": True}
    return {"ok": False, "message": "No saved network is in range.", "changed": False}


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["--reconnect"]:
        result = reconnect_best_network()
        print(result.get("message", ""))
        return 0 if result.get("ok") else 1
    print("Usage: herbos_wifi.py --reconnect", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
