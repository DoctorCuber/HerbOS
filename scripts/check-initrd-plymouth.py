#!/usr/bin/env python3
"""Fail unless a rebuilt initrd contains Plymouth, the HerbOS theme, and plymouthd.conf."""
from __future__ import annotations

import argparse
import gzip
import lzma
import shutil
import subprocess
import sys
from pathlib import Path

REQUIRED = (
    ("plymouthd", lambda names: any(name.rstrip("/").endswith("/plymouthd") or name.rstrip("/") == "plymouthd" for name in names)),
    ("herbos theme", lambda names: any("/plymouth/themes/herbos/" in name or name.rstrip("/").endswith("/plymouth/themes/herbos") for name in names)),
    ("plymouthd.conf", lambda names: any(name.rstrip("/").endswith("plymouthd.conf") for name in names)),
)


def _decompress(blob: bytes) -> bytes:
    if blob.startswith(b"\x1f\x8b"):
        return gzip.decompress(blob)
    if blob.startswith(b"\xfd7zXZ\x00"):
        return lzma.decompress(blob)
    if blob.startswith(b"\x28\xb5\x2f\xfd"):
        zstd = shutil.which("zstd")
        if not zstd:
            raise RuntimeError("zstd is required to inspect this initrd")
        return subprocess.check_output([zstd, "-d", "-c"], input=blob)
    return blob


def _cpio_names(blob: bytes) -> list[str]:
    names: list[str] = []
    offset = 0
    while offset + 110 <= len(blob):
        header = blob[offset:offset + 110]
        magic = header[:6]
        if magic not in (b"070701", b"070702"):
            break
        namesize = int(header[94:102], 16)
        filesize = int(header[54:62], 16)
        name_start = offset + 110
        name_end = name_start + namesize
        name = blob[name_start:name_end - 1].decode("utf-8", "replace")
        offset = name_end + ((4 - (name_end % 4)) % 4)
        offset += filesize + ((4 - ((offset + filesize) % 4)) % 4)
        if name == "TRAILER!!!":
            continue
        names.append(name.lstrip("./"))
    return names


def _python_list_initrd(path: Path) -> list[str]:
    data = path.read_bytes()
    names: list[str] = []
    offset = 0
    while offset < len(data):
        chunk = data[offset:]
        if chunk.startswith(b"070701") or chunk.startswith(b"070702"):
            parsed = _cpio_names(chunk)
            names.extend(parsed)
            consumed = 0
            # Advance past this archive so concatenated initrds can be read.
            cursor = 0
            while cursor + 110 <= len(chunk):
                header = chunk[cursor:cursor + 110]
                if header[:6] not in (b"070701", b"070702"):
                    break
                namesize = int(header[94:102], 16)
                filesize = int(header[54:62], 16)
                name_end = cursor + 110 + namesize
                name = chunk[cursor + 110:name_end - 1].decode("utf-8", "replace")
                cursor = name_end + ((4 - (name_end % 4)) % 4)
                cursor += filesize + ((4 - ((cursor + filesize) % 4)) % 4)
                if name == "TRAILER!!!":
                    consumed = cursor
                    break
            if consumed <= 0:
                break
            offset += consumed
            continue
        decoded = None
        for magic, decoder in (
            (b"\x1f\x8b", gzip.decompress),
            (b"\xfd7zXZ\x00", lzma.decompress),
        ):
            if chunk.startswith(magic):
                decoded = decoder(chunk)
                break
        if decoded is None and chunk.startswith(b"\x28\xb5\x2f\xfd"):
            decoded = _decompress(chunk)
        if decoded is None:
            next_magic = min(
                (
                    idx
                    for idx in (
                        chunk.find(b"\x1f\x8b"),
                        chunk.find(b"\x28\xb5\x2f\xfd"),
                        chunk.find(b"\xfd7zXZ\x00"),
                        chunk.find(b"070701"),
                    )
                    if idx > 0
                ),
                default=-1,
            )
            if next_magic < 0:
                break
            offset += next_magic
            continue
        names.extend(_cpio_names(decoded))
        break
    return names


def list_initrd(path: Path) -> list[str]:
    lsinitramfs = shutil.which("lsinitramfs")
    if lsinitramfs:
        result = subprocess.run(
            [lsinitramfs, str(path)],
            capture_output=True,
            text=True,
        )
        listing = [line.strip().lstrip("./") for line in result.stdout.splitlines() if line.strip()]
        if listing:
            return listing
        if result.returncode == 0:
            return listing
    return _python_list_initrd(path)


def missing_plymouth_files(path: Path) -> list[str]:
    names = list_initrd(path)
    return [label for label, present in REQUIRED if not present(names)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initrd", type=Path, help="Rebuilt initrd image")
    args = parser.parse_args()
    if not args.initrd.is_file() or args.initrd.stat().st_size == 0:
        print(f"ERROR: rebuilt initrd is missing: {args.initrd}", file=sys.stderr)
        return 1
    try:
        missing = missing_plymouth_files(args.initrd)
    except Exception as exc:
        print(f"ERROR: could not inspect rebuilt initrd {args.initrd}: {exc}", file=sys.stderr)
        return 1
    if missing:
        print(
            "ERROR: rebuilt initrd is missing Plymouth files: " + ", ".join(missing),
            file=sys.stderr,
        )
        print(f"Inspected {args.initrd}", file=sys.stderr)
        return 1
    print(f"Rebuilt initrd contains plymouthd, the herbos theme, and plymouthd.conf: {args.initrd}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
