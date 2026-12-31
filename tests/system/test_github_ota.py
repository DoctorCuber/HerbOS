"""HerbOS GitHub Release OTA source: signed manifests, channel isolation, and package pinning."""

import hashlib
import json
import socket
import subprocess
import sys
import tarfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "system" / "ota"))
sys.path.insert(0, str(REPO_ROOT / "ota-server"))

from app.crypto import sign_manifest  # noqa: E402
from herbos_ota_engine import HerbOSOTAEngine  # noqa: E402


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _gen_ed25519_pair(tmp_dir: Path):
    priv = tmp_dir / "test-ota.key"
    pub = tmp_dir / "test-ota.pub"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(priv)], check=True, capture_output=True)
    subprocess.run(["openssl", "pkey", "-in", str(priv), "-pubout", "-out", str(pub)], check=True, capture_output=True)
    return priv, pub


def _make_update_tar(dest: Path, files: dict) -> Path:
    with tarfile.open(str(dest), "w:gz") as tf:
        for rel, content in files.items():
            tmp = dest.parent / ("_tmp_" + rel.replace("/", "_"))
            tmp.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
            tf.add(str(tmp), arcname=rel)
            tmp.unlink()
    return dest


class GitHubReleaseMock:
    def __init__(self, host: str, port: int):
        self.host = host
        self.port = port
        self.releases = []
        self.files = {}
        self.httpd = None
        self.thread = None

    @property
    def api(self) -> str:
        return f"http://{self.host}:{self.port}"

    def download_url(self, tag: str, name: str) -> str:
        return f"{self.api}/download/{tag}/{name}"

    def add_release(self, tag: str, files: dict, prerelease: bool = False, draft: bool = False):
        assets = []
        for name, payload in files.items():
            self.files[f"/download/{tag}/{name}"] = payload
            assets.append({"name": name, "browser_download_url": self.download_url(tag, name)})
        self.releases.insert(0, {
            "tag_name": tag,
            "draft": draft,
            "prerelease": prerelease,
            "assets": assets,
        })

    def start(self):
        mock = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def do_GET(self):
                parsed = urlparse(self.path)
                if parsed.path == "/repos/DoctorCuber/HerbOS/releases":
                    body = json.dumps(mock.releases).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                payload = mock.files.get(parsed.path)
                if payload is None:
                    self.send_error(404)
                    return
                start = 0
                status = 200
                range_header = self.headers.get("Range", "")
                if range_header.startswith("bytes="):
                    start = int(range_header.split("=", 1)[1].split("-", 1)[0] or 0)
                    status = 206
                chunk = payload[start:]
                self.send_response(status)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(len(chunk)))
                if status == 206:
                    self.send_header("Content-Range", f"bytes {start}-{len(payload) - 1}/{len(payload)}")
                self.end_headers()
                self.wfile.write(chunk)

        self.httpd = ThreadingHTTPServer((self.host, self.port), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
        if self.thread:
            self.thread.join(timeout=3)


def _sign_manifest(priv: Path, manifest: dict) -> dict:
    signed = dict(manifest)
    signed["signature"] = sign_manifest(signed, priv)
    return signed


def _engine(tmp_path: Path, pub: Path, api: str, current: str = "1.0.0", channel: str = "stable") -> HerbOSOTAEngine:
    conf = tmp_path / f"ota-{channel}-{current}.conf"
    ver_file = tmp_path / "version"
    ver_file.write_text(current + "\n", encoding="utf-8")
    conf.write_text(
        "OTA_SOURCE=github\n"
        "OTA_GITHUB_REPO=DoctorCuber/HerbOS\n"
        f"OTA_GITHUB_API={api}\n"
        f"OTA_CHANNEL={channel}\n"
        f"OTA_PUBLIC_KEY={pub}\n"
        "OTA_PRODUCT=HerbOS\n"
        "OTA_ARCH=amd64\n"
        f"OTA_VERSION_FILE={ver_file}\n",
        encoding="utf-8",
    )
    return HerbOSOTAEngine(
        config_path=conf,
        work_dir=tmp_path / f"work-{channel}-{current}",
        version_file=ver_file,
        public_key_path=pub,
        apply_helper=REPO_ROOT / "system" / "scripts" / "herbos-ota-apply",
        allow_insecure_http_for_tests=True,
    )


def test_github_release_check_download_and_channel_isolation(tmp_path):
    priv, pub = _gen_ed25519_pair(tmp_path)
    mock = GitHubReleaseMock("127.0.0.1", _free_port())
    mock.start()
    try:
        pkg = _make_update_tar(tmp_path / "herbos-1.2.0-amd64.tar.gz", {"opt/herbos/launcher/release.txt": "1.2.0\n"})
        sha = hashlib.sha256(pkg.read_bytes()).hexdigest()
        stable = _sign_manifest(priv, {
            "product": "HerbOS",
            "channel": "stable",
            "latest_version": "1.2.0",
            "minimum_supported_version": "1.0.0",
            "architecture": "amd64",
            "release_date": "2026-12-31",
            "release_name": "HerbOS 1.2.0",
            "release_notes": "GitHub stable update",
            "package_url": mock.download_url("v1.2.0", pkg.name),
            "package_size": pkg.stat().st_size,
            "sha256": sha,
            "mandatory": False,
            "reboot_required": True,
        })
        beta_pkg = _make_update_tar(tmp_path / "herbos-1.3.0-beta1-amd64.tar.gz", {"opt/herbos/launcher/release.txt": "beta\n"})
        beta = _sign_manifest(priv, {
            "product": "HerbOS",
            "channel": "beta",
            "latest_version": "1.3.0-beta1",
            "minimum_supported_version": "1.0.0",
            "architecture": "amd64",
            "release_date": "2026-12-31",
            "release_name": "HerbOS 1.3.0 beta 1",
            "release_notes": "GitHub beta update",
            "package_url": mock.download_url("v1.3.0-beta1", beta_pkg.name),
            "package_size": beta_pkg.stat().st_size,
            "sha256": hashlib.sha256(beta_pkg.read_bytes()).hexdigest(),
            "mandatory": False,
            "reboot_required": True,
        })
        mock.add_release("v1.3.0-beta1", {
            "manifest.json": json.dumps(beta).encode("utf-8"),
            beta_pkg.name: beta_pkg.read_bytes(),
        }, prerelease=True)
        mock.add_release("v1.2.0", {
            "manifest.json": json.dumps(stable).encode("utf-8"),
            pkg.name: pkg.read_bytes(),
        })

        stable_engine = _engine(tmp_path, pub, mock.api, current="1.0.0", channel="stable")
        chk = stable_engine.check_for_updates()
        assert chk["ok"] is True
        assert chk["ota"]["latestVersion"] == "1.2.0"
        assert chk["ota"]["serverUrl"] == "https://github.com/DoctorCuber/HerbOS/releases"
        part = stable_engine.download_update(max_bytes_for_test_interrupt=64)
        assert part["ok"] is False and part["downloadedBytes"] == 64
        done = stable_engine.download_update()
        assert done["ok"] is True
        assert done["ota"]["downloaded"] is True

        beta_engine = _engine(tmp_path, pub, mock.api, current="1.0.0", channel="beta")
        beta_chk = beta_engine.check_for_updates()
        assert beta_chk["ok"] is True
        assert beta_chk["ota"]["latestVersion"] == "1.3.0-beta1"
    finally:
        mock.stop()


def test_github_release_rejects_bad_signature_and_foreign_package_url(tmp_path):
    priv, pub = _gen_ed25519_pair(tmp_path)
    mock = GitHubReleaseMock("127.0.0.1", _free_port())
    mock.start()
    try:
        pkg = _make_update_tar(tmp_path / "herbos-1.2.0-amd64.tar.gz", {"opt/herbos/x.txt": "hello"})
        manifest = _sign_manifest(priv, {
            "product": "HerbOS",
            "channel": "stable",
            "latest_version": "1.2.0",
            "minimum_supported_version": "1.0.0",
            "architecture": "amd64",
            "release_date": "2026-12-31",
            "release_name": "HerbOS 1.2.0",
            "release_notes": "GitHub stable update",
            "package_url": mock.download_url("v1.2.0", pkg.name),
            "package_size": pkg.stat().st_size,
            "sha256": hashlib.sha256(pkg.read_bytes()).hexdigest(),
            "mandatory": False,
            "reboot_required": True,
        })
        forged = dict(manifest)
        forged["signature"] = "AAAA" + manifest["signature"][4:]
        mock.add_release("v1.2.0", {"manifest.json": json.dumps(forged).encode("utf-8"), pkg.name: pkg.read_bytes()})
        engine = _engine(tmp_path, pub, mock.api)
        bad = engine.check_for_updates()
        assert bad["ok"] is False
        assert "Ed25519 signature" in bad["message"]

        engine_prod = HerbOSOTAEngine(
            config_path=REPO_ROOT / "system/configuration/ota.conf",
            work_dir=tmp_path / "prod-work",
            public_key_path=pub,
            allow_insecure_http_for_tests=False,
        )
        foreign = dict(manifest)
        foreign.pop("signature", None)
        foreign["package_url"] = "https://example.invalid/herbos-1.2.0-amd64.tar.gz"
        foreign = _sign_manifest(priv, foreign)
        ok, reason = engine_prod.validate_manifest(foreign, "stable")
        assert ok is False
        assert "outside" in reason
    finally:
        mock.stop()


def test_github_source_is_default_for_legacy_update_urls(tmp_path):
    conf = tmp_path / "legacy.conf"
    conf.write_text("OTA_BASE_URL=https://updates.example.invalid\nOTA_CHANNEL=stable\n", encoding="utf-8")
    engine = HerbOSOTAEngine(config_path=conf, work_dir=tmp_path / "legacy-work")
    assert engine.get_source() == "github"
    assert engine.get_base_url() == "https://github.com/DoctorCuber/HerbOS/releases"
