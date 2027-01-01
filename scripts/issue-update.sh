#!/usr/bin/env bash
# Issue Update: build the HerbOS update package and installer ISO, then publish
# both as GitHub Release assets so installed TVs can download the signed update.
set -euo pipefail

script="$(readlink -f "$0")"
repo="$(cd "$(dirname "$script")/.." && pwd)"
cd "$repo"

# GitHub CLI and the signing key belong to the login user. If this script is
# started with sudo, drop back to that user and ask for sudo only for the ISO.
if [[ ${EUID} -eq 0 ]]; then
    if [[ -n ${SUDO_USER:-} && $SUDO_USER != root ]]; then
        exec sudo -u "$SUDO_USER" -H -- "$script" "$@"
    fi
    echo "Run ./scripts/issue-update.sh as your user. The script asks for sudo only when it builds the ISO." >&2
    exit 1
fi

export PATH="$HOME/.local/bin:$PATH"

channel=""
min_version="1.5.0"
base="$repo/dist/base/HerbOS-1.6.4-amd64.iso"
dry_run=0
allow_dirty=0

usage() {
    cat <<'EOF'
Usage: ./scripts/issue-update.sh [options]

Build the current HerbOS version, write the installer ISO, sign the update
manifest, and publish the GitHub Release assets. Run this as your user, not
with sudo. The script asks for a sudo password only when it needs root.

Options:
  --channel stable|beta|development   Release channel (default: stable, or beta if the version is a beta)
  --min-version X.Y.Z                 Oldest installed version allowed to update (default: 1.5.0)
  --base PATH                         Pinned base ISO (default: dist/base/HerbOS-1.6.4-amd64.iso)
  --dry-run                           Build and sign locally without creating the GitHub Release
  --allow-dirty                       Permit publishing from a dirty working tree
  -h, --help                          Show this help
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --channel) channel="${2:?}"; shift 2 ;;
        --min-version) min_version="${2:?}"; shift 2 ;;
        --base) base="${2:?}"; shift 2 ;;
        --dry-run) dry_run=1; shift ;;
        --allow-dirty) allow_dirty=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
    esac
done

log() { printf '[issue-update] %s\n' "$*"; }
die() { printf '[issue-update] %s\n' "$*" >&2; exit 1; }

need() { command -v "$1" >/dev/null 2>&1 || die "Missing command: $1"; }

version="$(tr -d '[:space:]' < "$repo/system/configuration/version")"
pkg_version="$(python3 -c 'import json; print(json.load(open("launcher/package.json"))["version"])')"
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+(-beta[0-9]+)?$ ]] || die "Unsupported version: $version"
[[ $version == "$pkg_version" ]] || die "launcher/package.json is $pkg_version, version file is $version"
if [[ -z $channel ]]; then
    if [[ $version == *-beta* ]]; then channel=beta; else channel=stable; fi
fi
case "$channel" in
    stable|beta|development) ;;
    *) die "Channel must be stable, beta, or development" ;;
esac
if [[ $channel == stable && $version == *-beta* ]]; then
    die "A beta version cannot be published on the stable channel"
fi

tag="v$version"
out="$repo/dist/$version"
package="$out/herbos-$version-amd64.tar.gz"
iso="$out/HerbOS-$version-amd64.iso"
notes="$repo/docs/RELEASE-$version.md"
key="$repo/ota-server/keys/herbos-ota-signing.key"
github_repo="${HERBOS_GITHUB_REPO:-DoctorCuber/HerbOS}"

need python3
need npm
need sha256sum
need gh
need sudo
need_build_tools() {
    local missing=0
    local cmd
    for cmd in meson ninja cmake pkg-config gcc; do
        command -v "$cmd" >/dev/null 2>&1 || missing=1
    done
    if [[ $missing -eq 1 ]] || ! pkg-config --exists wlroots-0.18 && ! pkg-config --exists wlroots; then
        die "Install the compositor build packages first:
  sudo apt-get install -y meson ninja-build cmake build-essential pkg-config \\
    libwlroots-dev libwayland-dev libxkbcommon-dev libgstreamer1.0-dev \\
    libgstreamer-plugins-base1.0-dev libplist-dev libssl-dev"
    fi
}
need_build_tools
[[ -f $notes ]] || die "Release notes missing: $notes"
[[ -f $key ]] || die "Signing key missing: $key"
[[ -f $base ]] || die "Pinned base ISO missing: $base"
gh auth status >/dev/null 2>&1 || die "GitHub CLI is not logged in. Run: gh auth login"

reclaim() {
    local path="$1"
    [[ -e $path ]] || return 0
    if [[ ! -w $path ]] || find "$path" ! -user "$(id -u)" -print -quit | grep -q .; then
        log "Taking ownership of $path"
        sudo chown -R "$(id -u):$(id -g)" "$path"
    fi
}

if [[ $dry_run -eq 0 ]]; then
    if [[ $allow_dirty -eq 0 && -n "$(git status --porcelain)" ]]; then
        die "Working tree is dirty. Commit the release source first, or pass --allow-dirty."
    fi
    git rev-parse --verify '@{u}' >/dev/null 2>&1 || die "Current branch has no upstream. Push it before publishing."
    [[ "$(git rev-parse HEAD)" == "$(git rev-parse '@{u}')" ]] || die "HEAD is not pushed. Push the release commit before publishing."
    if gh release view "$tag" --repo "$github_repo" >/dev/null 2>&1; then
        die "GitHub release $tag already exists on $github_repo"
    fi
fi

log "Building HerbOS $version for the $channel channel"
reclaim "$repo/launcher/dist"
reclaim "$repo/dist/jellyfin-player"
reclaim "$repo/dist/mirror-runtime"
reclaim "$repo/dist/herbos-cage"
reclaim "$repo/dist/cage-LICENSE"
./scripts/build-launcher.sh
python3 scripts/prepare-jellyfin.py
python3 scripts/prepare-overlay.py
python3 scripts/prepare-mirror.py
python3 scripts/build-beta-ota.py
(cd "$out" && sha256sum -c "herbos-$version-amd64.tar.gz.sha256")

if [[ -f $iso && -f $iso.sha256 ]]; then
    log "Reusing existing ISO $iso"
    (cd "$out" && sha256sum -c "HerbOS-$version-amd64.iso.sha256")
else
    log "Building installer ISO"
    if [[ $EUID -eq 0 ]]; then
        ./scripts/build-stable-iso.sh "$base"
    else
        sudo ./scripts/build-stable-iso.sh "$base"
    fi
fi
[[ -f $iso && -f $iso.sha256 ]] || die "ISO build did not produce $iso"
reclaim "$out"
(cd "$out" && sha256sum -c "HerbOS-$version-amd64.iso.sha256")

log "Signing the update manifest"
python3 scripts/publish-github-ota.py \
    "$package" \
    --version "$version" \
    --channel "$channel" \
    --min-version "$min_version" \
    --name "HerbOS $version" \
    --notes-file "$notes" \
    --repo "$github_repo" \
    --tag "$tag"

manifest="$out/manifest.json"
[[ -f $manifest ]] || die "Signed manifest was not written"

if [[ $dry_run -eq 1 ]]; then
    log "Dry run complete. Signed assets are in $out"
    exit 0
fi

log "Creating draft GitHub release $tag"
create=(gh release create "$tag"
    "$package"
    "$package.sha256"
    "$manifest"
    "$iso"
    "$iso.sha256"
    --repo "$github_repo"
    --target "$(git rev-parse HEAD)"
    --title "HerbOS $version"
    --notes-file "$notes"
    --draft
)
if [[ $channel != stable ]]; then
    create+=(--prerelease)
fi
"${create[@]}"

log "Publishing $tag"
gh release edit "$tag" --repo "$github_repo" --draft=false
log "Published https://github.com/$github_repo/releases/tag/$tag"
log "TVs on the $channel channel can install HerbOS $version from Settings → Software Updates"
