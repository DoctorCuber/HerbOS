#!/usr/bin/env python3
"""Refuse a HerbOS build or release when the OTA signing keys do not match."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PRIVATE = ROOT / "ota-server" / "keys" / "herbos-ota-signing.key"
PUBLIC_PATHS = (
    ROOT / "system" / "configuration" / "ota-signing.pub",
    ROOT / "ota-server" / "keys" / "herbos-ota-signing.pub",
)


def normalize_public_key(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 3 or lines[0] != "-----BEGIN PUBLIC KEY-----" or lines[-1] != "-----END PUBLIC KEY-----":
        raise ValueError("OTA public key is not a PEM public key")
    return "\n".join(lines) + "\n"


def load_public_key(path: Path) -> str:
    if not path.is_file():
        raise ValueError(f"OTA public key missing: {path}")
    return normalize_public_key(path.read_text(encoding="utf-8"))


def derive_public_key(private_key: Path) -> str:
    if not private_key.is_file():
        raise ValueError(f"OTA private signing key missing: {private_key}")
    result = subprocess.run(
        ["openssl", "pkey", "-in", str(private_key), "-pubout"],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise ValueError(f"Could not read OTA private signing key: {result.stderr.strip()}")
    return normalize_public_key(result.stdout)


def check_ota_keys(private_key: Path = DEFAULT_PRIVATE, require_private: bool = False) -> str:
    public_keys = [load_public_key(path) for path in PUBLIC_PATHS]
    if len(set(public_keys)) != 1:
        raise ValueError(
            "OTA public keys differ: system/configuration/ota-signing.pub and "
            "ota-server/keys/herbos-ota-signing.pub must be identical"
        )
    image_key = public_keys[0]
    if not private_key.is_file():
        if require_private:
            raise ValueError(f"OTA private signing key missing: {private_key}")
        return image_key
    derived = derive_public_key(private_key)
    if derived != image_key:
        raise ValueError(
            "OTA signing key mismatch: the public key baked into HerbOS images "
            "does not match ota-server/keys/herbos-ota-signing.key. "
            "Restore the matching public key before building or publishing, "
            "or TVs will reject updates with an Ed25519 verification error."
        )
    return image_key


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-key", type=Path, default=DEFAULT_PRIVATE)
    parser.add_argument("--require-private", action="store_true")
    args = parser.parse_args()
    try:
        check_ota_keys(args.private_key, require_private=args.require_private)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print("OTA signing keys match.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
