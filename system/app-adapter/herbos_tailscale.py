#!/usr/bin/env python3
"""Install Tailscale when needed and drive login from HerbOS Settings."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

AUTH_URL_RE = re.compile(r"https://login\.tailscale\.com/\S+")
INSTALL_SCRIPT = Path("/opt/herbos/scripts/install-tailscale.sh")
REPO_INSTALL_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "install-tailscale.sh"

_login_lock = threading.Lock()
_login_proc: Optional[subprocess.Popen[str]] = None
_login_url = ""
_login_error = ""


def _run(cmd: list[str], timeout: float = 8.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)


def tailscale_bin() -> Optional[str]:
    return shutil.which("tailscale")


def installed() -> bool:
    return tailscale_bin() is not None and (shutil.which("tailscaled") is not None or Path("/usr/sbin/tailscaled").exists())


def _ensure_daemon() -> None:
    if shutil.which("systemctl"):
        _run(["systemctl", "enable", "--now", "tailscaled.service"], timeout=15.0)


def _status_json() -> Dict[str, Any]:
    binary = tailscale_bin()
    if not binary:
        return {}
    res = _run([binary, "status", "--json"], timeout=5.0)
    if res.returncode != 0 or not res.stdout.strip():
        return {}
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def get_status() -> Dict[str, Any]:
    global _login_url, _login_error
    if not installed():
        return {
            "installed": False,
            "loggedIn": False,
            "backendState": "NotInstalled",
            "ip": None,
            "hostname": "",
            "authUrl": "",
            "loginPending": False,
            "message": "Tailscale is not installed yet.",
        }
    _ensure_daemon()
    data = _status_json()
    backend = str(data.get("BackendState") or "")
    self_info = data.get("Self") if isinstance(data.get("Self"), dict) else {}
    ips = self_info.get("TailscaleIPs") if isinstance(self_info.get("TailscaleIPs"), list) else []
    ipv4 = next((str(ip) for ip in ips if ":" not in str(ip)), None)
    auth_url = str(data.get("AuthURL") or _login_url or "")
    logged_in = backend == "Running" and bool(ipv4)
    if logged_in:
        _login_url = ""
        _login_error = ""
    return {
        "installed": True,
        "loggedIn": logged_in,
        "backendState": backend or "Unknown",
        "ip": ipv4,
        "hostname": str(self_info.get("HostName") or data.get("MagicDNSSuffix") or ""),
        "authUrl": auth_url,
        "loginPending": bool(auth_url) and not logged_in,
        "message": _login_error or ("Connected to Tailscale." if logged_in else "Sign in to Tailscale from Settings."),
    }


def install_tailscale() -> Dict[str, Any]:
    if installed():
        _ensure_daemon()
        status = get_status()
        status["ok"] = True
        status["message"] = "Tailscale is already installed."
        return status
    script = INSTALL_SCRIPT if INSTALL_SCRIPT.is_file() else REPO_INSTALL_SCRIPT
    if not script.is_file():
        return {"ok": False, "message": "Tailscale installer is missing from this image."}
    res = subprocess.run(["/bin/bash", str(script)], capture_output=True, text=True, timeout=180, check=False)
    if res.returncode != 0 or not installed():
        detail = (res.stderr or res.stdout or "Tailscale install failed.").strip().splitlines()
        return {"ok": False, "message": detail[-1] if detail else "Tailscale install failed."}
    _ensure_daemon()
    status = get_status()
    status["ok"] = True
    status["message"] = "Tailscale installed. Sign in to join your tailnet."
    return status


def _capture_login_output(proc: subprocess.Popen[str]) -> None:
    global _login_url, _login_error
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            match = AUTH_URL_RE.search(line)
            if match:
                _login_url = match.group(0).rstrip(").,]")
        proc.wait(timeout=1)
        if proc.returncode not in (0, None) and not _login_url:
            _login_error = "Tailscale login did not start."
    except Exception as exc:
        _login_error = str(exc)


def start_login() -> Dict[str, Any]:
    global _login_proc, _login_url, _login_error
    if not installed():
        installed_now = install_tailscale()
        if not installed_now.get("ok"):
            return installed_now
    _ensure_daemon()
    status = get_status()
    if status.get("loggedIn"):
        status["ok"] = True
        return status
    with _login_lock:
        if _login_proc is not None and _login_proc.poll() is None and _login_url:
            status = get_status()
            status["ok"] = True
            status["message"] = "Open the Tailscale login link on your phone or computer."
            return status
        _login_url = ""
        _login_error = ""
        binary = tailscale_bin()
        if not binary:
            return {"ok": False, "message": "Tailscale is not installed."}
        _login_proc = subprocess.Popen(
            [binary, "up", "--accept-dns=false", "--timeout=15m"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        threading.Thread(target=_capture_login_output, args=(_login_proc,), daemon=True).start()
    deadline = time.time() + 8
    while time.time() < deadline and not _login_url:
        status = get_status()
        if status.get("authUrl") or status.get("loggedIn"):
            break
        time.sleep(0.25)
    status = get_status()
    status["ok"] = bool(status.get("loggedIn") or status.get("authUrl"))
    status["message"] = (
        "Connected to Tailscale."
        if status.get("loggedIn")
        else "Open the Tailscale login link on your phone or computer."
        if status.get("authUrl")
        else (_login_error or "Tailscale did not return a login link.")
    )
    return status


def logout() -> Dict[str, Any]:
    global _login_proc, _login_url
    binary = tailscale_bin()
    if not binary:
        return {"ok": False, "message": "Tailscale is not installed."}
    if _login_proc is not None and _login_proc.poll() is None:
        _login_proc.terminate()
    _login_url = ""
    res = _run([binary, "logout"], timeout=15.0)
    if res.returncode != 0:
        return {"ok": False, "message": (res.stderr or res.stdout or "Could not log out of Tailscale.").strip()}
    status = get_status()
    status["ok"] = True
    status["message"] = "Logged out of Tailscale."
    return status
