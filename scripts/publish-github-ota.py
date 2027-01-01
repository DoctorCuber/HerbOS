#!/usr/bin/env python3
"""Sign a HerbOS OTA package and optionally publish it as a GitHub Release."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "ota-server"))
sys.path.insert(0, str(ROOT / "system" / "ota"))

from app.crypto import compute_file_sha256, sign_manifest  # noqa: E402
from herbos_ota_engine import parse_semver  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
from importlib.machinery import SourceFileLoader

check_ota_keys = SourceFileLoader(
    "check_ota_keys", str(ROOT / "scripts" / "check-ota-keys.py")
).load_module().check_ota_keys

DEFAULT_REPO = "DoctorCuber/HerbOS"
DEFAULT_KEY = ROOT / "ota-server" / "keys" / "herbos-ota-signing.key"
CHANNELS = ("stable", "beta", "development")


def infer_version(filename: str) -> str:
    for part in filename.replace("_", "-").split("-"):
        try:
            parse_semver(part)
            return part
        except ValueError:
            continue
    # Filenames look like herbos-1.7.2-amd64.tar.gz
    bits = filename.split("-")
    for i, bit in enumerate(bits):
        candidate = bit
        if i + 1 < len(bits) and bits[i + 1].startswith("beta"):
            candidate = f"{bit}-{bits[i + 1]}"
        try:
            parse_semver(candidate)
            return candidate
        except ValueError:
            continue
    return ""


def github_download_url(repo: str, tag: str, filename: str) -> str:
    return f"https://github.com/{repo}/releases/download/{tag}/{filename}"


def build_signed_manifest(args: argparse.Namespace, package: Path) -> dict:
    version = args.version or infer_version(package.name)
    if not version:
        raise SystemExit("Could not infer version from filename; pass --version X.Y.Z")
    parse_semver(version)
    parse_semver(args.min_version)
    tag = args.tag or f"v{version}"
    notes = args.notes
    if args.notes_file:
        notes = Path(args.notes_file).read_text(encoding="utf-8").strip()
    if not notes:
        notes = f"HerbOS {version} ({args.channel}) release."
    manifest = {
        "product": args.product,
        "channel": args.channel,
        "latest_version": version,
        "minimum_supported_version": args.min_version,
        "architecture": args.arch,
        "release_date": time.strftime("%Y-%m-%d", time.gmtime()),
        "release_name": args.name or f"HerbOS {version}",
        "release_notes": notes,
        "package_url": github_download_url(args.repo, tag, package.name),
        "package_size": package.stat().st_size,
        "sha256": compute_file_sha256(package),
        "mandatory": bool(args.mandatory),
        "reboot_required": not bool(args.no_reboot),
    }
    key = Path(args.private_key)
    if not key.is_file():
        raise SystemExit(f"Ed25519 private signing key missing: {key}")
    try:
        check_ota_keys(key, require_private=True)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    manifest["signature"] = sign_manifest(manifest, key)
    # Confirm the signed manifest verifies with the public key shipped to TVs.
    sys.path.insert(0, str(ROOT / "system" / "ota"))
    from herbos_ota_engine import verify_ed25519_manifest
    if not verify_ed25519_manifest(manifest, ROOT / "system" / "configuration" / "ota-signing.pub"):
        raise SystemExit("Signed manifest does not verify with system/configuration/ota-signing.pub")
    return manifest


def upload_release(args: argparse.Namespace, package: Path, manifest_path: Path, checksum_path: Path, version: str) -> None:
    tag = args.tag or f"v{version}"
    notes = args.notes
    if args.notes_file:
        notes = Path(args.notes_file).read_text(encoding="utf-8")
    cmd = [
        "gh", "release", "create", tag,
        str(package), str(manifest_path), str(checksum_path),
        "--repo", args.repo,
        "--title", args.name or f"HerbOS {version}",
        "--notes", notes or f"HerbOS {version}",
    ]
    if args.channel != "stable":
        cmd.append("--prerelease")
    subprocess.run(cmd, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Built OTA archive, for example dist/1.7.2/herbos-1.7.2-amd64.tar.gz")
    parser.add_argument("--version", default="", help="Semantic version (inferred from filename if omitted)")
    parser.add_argument("--channel", default="stable", choices=CHANNELS)
    parser.add_argument("--arch", default="amd64")
    parser.add_argument("--min-version", default="1.5.0")
    parser.add_argument("--name", default="")
    parser.add_argument("--notes", default="")
    parser.add_argument("--notes-file", default="")
    parser.add_argument("--tag", default="", help="Git tag to publish, default v<version>")
    parser.add_argument("--repo", default=os.environ.get("HERBOS_GITHUB_REPO", DEFAULT_REPO))
    parser.add_argument("--product", default="HerbOS")
    parser.add_argument("--private-key", default=str(DEFAULT_KEY))
    parser.add_argument("--mandatory", action="store_true")
    parser.add_argument("--no-reboot", action="store_true")
    parser.add_argument("--upload", action="store_true", help="Create the GitHub release and upload the signed assets")
    args = parser.parse_args()

    package = args.package.resolve()
    if not package.is_file():
        raise SystemExit(f"Package not found: {package}")

    manifest = build_signed_manifest(args, package)
    manifest_path = package.with_name("manifest.json")
    checksum_path = package.with_name(package.name + ".sha256")
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    checksum_path.write_text(f"{manifest['sha256']}  {package.name}\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    print(f"Wrote {manifest_path}")
    print(f"Wrote {checksum_path}")

    if args.upload:
        upload_release(args, package, manifest_path, checksum_path, manifest["latest_version"])
        print(f"Published {args.repo} {args.tag or ('v' + manifest['latest_version'])}")
    else:
        print("Signed assets are ready. Re-run with --upload to publish the GitHub release.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
