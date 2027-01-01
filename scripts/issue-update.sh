#!/usr/bin/env bash
# Build the HerbOS update package, remaster the installer ISO, then sign and
# publish both as GitHub Release assets.
set -euo pipefail
umask 022

script="$(readlink -f "$0")"
repo="$(cd "$(dirname "$script")/.." && pwd)"
cd "$repo"

# GitHub CLI, npm, and Docker credentials belong to the login user. If this
# script is started with sudo, drop back to that user and ask for sudo only
# when the ISO needs root.
if [[ ${EUID} -eq 0 ]]; then
    if [[ -n ${SUDO_USER:-} && $SUDO_USER != root ]]; then
        publish_home="$(getent passwd "$SUDO_USER" | cut -d: -f6)"
        exec sudo -u "$SUDO_USER" -H -- env \
            "PATH=$publish_home/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" \
            "$script" "$@"
    fi
    echo "Run ./scripts/issue-update.sh as your user. The script asks for sudo only when it builds the ISO." >&2
    exit 1
fi

export PATH="$HOME/.local/bin:$PATH"

channel=""
min_version="1.5.0"
base=""
dry_run=0
allow_dirty=0

usage() {
    cat <<'EOF'
Usage: ./scripts/issue-update.sh [base-iso] [options]
       sudo ./scripts/issue-update.sh [base-iso] [options]

Build the current HerbOS update package, remaster the installer ISO from the
pinned Debian live base, sign the update manifest, and publish the GitHub
Release assets.

Options:
  --channel stable|beta|development   Release channel (default: stable, or beta if the version is a beta)
  --min-version X.Y.Z                 Oldest installed version allowed to update (default: 1.5.0)
  --dry-run                           Build and sign locally without creating the GitHub Release
  --allow-dirty                       Permit publishing from a dirty working tree
  -h, --help                          Show this help
EOF
}

positional=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --channel) channel="${2:?}"; shift 2 ;;
        --min-version) min_version="${2:?}"; shift 2 ;;
        --dry-run) dry_run=1; shift ;;
        --allow-dirty) allow_dirty=1; shift ;;
        -h|--help) usage; exit 0 ;;
        --*) echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
        *) positional+=("$1"); shift ;;
    esac
done
if [[ ${#positional[@]} -gt 1 ]]; then
    usage >&2
    exit 1
fi
base="${positional[0]:-$repo/dist/base/HerbOS-1.6.4-amd64.iso}"

log() { printf '[issue-update] %s\n' "$*"; }
die() { printf '[issue-update] %s\n' "$*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "Missing command: $1"; }

reclaim() {
    local path="$1"
    [[ -e $path ]] || return 0
    if [[ ! -w $path ]] || find "$path" ! -user "$(id -u)" -print -quit | grep -q .; then
        log "Taking ownership of $path"
        sudo chown -R "$(id -u):$(id -g)" "$path"
    fi
}

version="$(tr -d '[:space:]' < "$repo/system/configuration/version")"
pkg_version="$(python3 -c 'import json; print(json.load(open("launcher/package.json"))["version"])')"
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "ISO builds need a stable X.Y.Z version, got $version"
[[ $version == "$pkg_version" ]] || die "launcher/package.json is $pkg_version, version file is $version"
if [[ -z $channel ]]; then
    channel=stable
fi
case "$channel" in
    stable|beta|development) ;;
    *) die "Channel must be stable, beta, or development" ;;
esac

tag="v$version"
out="$repo/dist/$version"
package_name="herbos-$version-amd64.tar.gz"
package="$out/$package_name"
iso_name="HerbOS-$version-amd64.iso"
iso="$out/$iso_name"
notes="$repo/docs/RELEASE-$version.md"
key="$repo/ota-server/keys/herbos-ota-signing.key"
github_repo="${HERBOS_GITHUB_REPO:-DoctorCuber/HerbOS}"

need python3
need npm
need sha256sum
need gh
need sudo
[[ -f $notes ]] || die "Release notes missing: $notes"
[[ -f $key ]] || die "Signing key missing: $key"
python3 "$repo/scripts/check-ota-keys.py" --require-private || die "OTA signing keys do not match"
[[ -f $base ]] || die "Pinned base ISO missing: $base"
if ! gh auth status; then
    die "GitHub CLI is not logged in. Run: gh auth login"
fi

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

log "Building HerbOS $version update package"
reclaim "$repo/launcher/dist"
reclaim "$repo/launcher/node_modules"
reclaim "$repo/dist/jellyfin-player"
reclaim "$repo/dist/jellyfin-packages"
reclaim "$repo/dist/mirror-runtime"
reclaim "$repo/dist/mirror-downloads"
reclaim "$repo/dist/herbos-cage"
reclaim "$repo/dist/cage-LICENSE"
reclaim "$out"
./scripts/build-launcher.sh
python3 scripts/prepare-jellyfin.py
python3 scripts/prepare-overlay.py
python3 scripts/prepare-mirror.py
python3 scripts/build-beta-ota.py
[[ -f $package && -f $package.sha256 ]] || die "Update package was not written: $package"
(cd "$out" && sha256sum -c "$package_name.sha256")

log "Building installer ISO"
reclaim "$out"
rm -f "$iso" "$iso.sha256"
sudo "$repo/scripts/build-stable-iso.sh" "$base"
[[ -f $iso && -f $iso.sha256 ]] || die "ISO build did not produce $iso"
reclaim "$out"
(cd "$out" && sha256sum -c "$iso_name.sha256")

log "Signing the update manifest"
python3 "$repo/scripts/publish-github-ota.py" \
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
