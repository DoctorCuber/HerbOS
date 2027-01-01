import importlib.machinery
import importlib.util
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def load_checker():
    loader = importlib.machinery.SourceFileLoader(
        "check_ota_keys", str(REPO_ROOT / "scripts/check-ota-keys.py")
    )
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def write_keypair(tmp_path: Path):
    private_key = tmp_path / "ota.key"
    public_key = tmp_path / "ota.pub"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", str(private_key)], check=True, capture_output=True)
    subprocess.run(["openssl", "pkey", "-in", str(private_key), "-pubout", "-out", str(public_key)], check=True, capture_output=True)
    return private_key, public_key.read_text(encoding="utf-8")


def test_matching_ota_keys_are_accepted(tmp_path, monkeypatch):
    checker = load_checker()
    private_key, public_text = write_keypair(tmp_path)
    image_pub = tmp_path / "image.pub"
    server_pub = tmp_path / "server.pub"
    image_pub.write_text(public_text, encoding="utf-8")
    server_pub.write_text(public_text, encoding="utf-8")
    monkeypatch.setattr(checker, "PUBLIC_PATHS", (image_pub, server_pub))
    assert checker.check_ota_keys(private_key, require_private=True) == checker.normalize_public_key(public_text)


def test_mismatched_ota_keys_are_rejected(tmp_path, monkeypatch):
    checker = load_checker()
    private_key, _ = write_keypair(tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    _, other_public = write_keypair(other)
    image_pub = tmp_path / "image.pub"
    server_pub = tmp_path / "server.pub"
    image_pub.write_text(other_public, encoding="utf-8")
    server_pub.write_text(other_public, encoding="utf-8")
    monkeypatch.setattr(checker, "PUBLIC_PATHS", (image_pub, server_pub))
    with pytest.raises(ValueError, match="mismatch"):
        checker.check_ota_keys(private_key, require_private=True)


def test_release_machine_keys_match_when_private_key_is_present():
    checker = load_checker()
    private_key = REPO_ROOT / "ota-server/keys/herbos-ota-signing.key"
    if not private_key.is_file():
        pytest.skip("Release signing key is not on this machine")
    checker.check_ota_keys(private_key, require_private=True)


def test_build_and_publish_scripts_refuse_key_mismatch():
    publish = (REPO_ROOT / "scripts/publish-github-ota.py").read_text(encoding="utf-8")
    issue = (REPO_ROOT / "scripts/issue-update.sh").read_text(encoding="utf-8")
    iso = (REPO_ROOT / "scripts/build-stable-iso.sh").read_text(encoding="utf-8")
    configure = (REPO_ROOT / "scripts/configure-system.sh").read_text(encoding="utf-8")
    ota = (REPO_ROOT / "scripts/build-beta-ota.py").read_text(encoding="utf-8")
    assert "check_ota_keys" in publish
    assert "verify_ed25519_manifest" in publish
    assert "check-ota-keys.py" in issue
    assert "check-ota-keys.py" in iso
    assert "check-ota-keys.py" in configure
    assert 'etc/herbos/ota-signing.pub' in ota
