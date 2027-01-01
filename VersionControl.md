# HerbOS version control and worldwide updates

This document explains how to publish a HerbOS update so every installed TV can find it, verify it, and install it from GitHub Release assets.

Installed TVs read signed files attached to a GitHub Release on [DoctorCuber/HerbOS](https://github.com/DoctorCuber/HerbOS). GitHub delivers those files. The TV checks the Ed25519 signature and SHA-256 hash, then installs the package.

## What a TV does

1. **Settings → Software Updates** or the background checker asks GitHub for recent releases on [DoctorCuber/HerbOS](https://github.com/DoctorCuber/HerbOS/releases).
2. The TV skips drafts. On the **Stable** channel it also skips prereleases.
3. It downloads the release asset named `manifest.json`.
4. It accepts that manifest only when all of these are true:
   - the Ed25519 signature matches [`/etc/herbos/ota-signing.pub`](system/configuration/ota-signing.pub)
   - `product` is `HerbOS`
   - `channel` matches the channel selected on the TV
   - `architecture` is `amd64`
   - `package_url` is an HTTPS download from this repository's GitHub releases
   - the offered version is newer than the installed version
   - the installed version is at least `minimum_supported_version`
5. The TV downloads the `.tar.gz` from `package_url`, including resume after a reboot.
6. It checks the file size and SHA-256 from the signed manifest.
7. The apply helper installs the package, leaves home directories, Wi-Fi, SSH, and update configuration in place, and saves a rollback snapshot.
8. The TV asks for a restart.

Auto-check runs about every six hours while no app is playing. A person still chooses **Download**, **Install**, and **Restart** on the TV unless a later release changes that flow.

The update source lives in [`system/configuration/ota.conf`](system/configuration/ota.conf):

```text
OTA_SOURCE=github
OTA_GITHUB_REPO=DoctorCuber/HerbOS
OTA_GITHUB_API=https://api.github.com
OTA_CHANNEL=stable
```

`/etc/herbos/ota.conf` stays in place during an update. A TV keeps the update source that was installed with its image.

## Who can receive an update

A TV can install GitHub Release updates only after it is running the GitHub-aware updater.

| TV state | What to do |
| --- | --- |
| Fresh install from a HerbOS ISO built from this tree | Use Software Updates after the first GitHub release is published. |
| Already installed from an older image that still points at a custom update URL | Install a new ISO built from this tree, or replace the OTA client and `/etc/herbos/ota.conf` on that TV, then restart the update service. |
| Live USB session | Updates apply to installed systems. Rebuild or rewrite the USB for a new live image. |

Until the first signed GitHub release exists, a GitHub-aware TV reports that no release is published on that channel yet.

## Files a release must carry

Each published version needs these GitHub Release assets:

| Asset | Purpose |
| --- | --- |
| `herbos-<version>-amd64.tar.gz` | The update package the TV installs |
| `herbos-<version>-amd64.tar.gz.sha256` | Human-readable checksum for the package |
| `manifest.json` | Signed metadata the TV reads first |

Optional extra assets, such as the installer ISO and its checksum, help people who are installing from scratch. The updater itself needs the package, the signed manifest, and the public key already on the TV.

GitHub rejects files larger than 100 MiB inside the git tree. The update archive is about 105 MiB, so it belongs on the release as an asset. `.gitignore` already excludes `*.tar.gz` and `/dist/`.

The repository must stay public. TVs download release assets without a GitHub token.

## Channels

| TV channel | GitHub releases the TV will consider | Manifest `channel` |
| --- | --- | --- |
| Stable | Published releases that are not marked prerelease | `stable` |
| Beta | Published releases, including prereleases | `beta` |
| Development | Published releases, including prereleases | `development` |

Publish a beta or development build as a GitHub prerelease. Publish a stable build as a normal release. The signed manifest channel must match the TV channel. A stable TV ignores a beta manifest even if that file is attached to a release.

Use versions the updater already understands:

- Stable: `1.7.3`
- Beta: `1.7.3-beta1`
- Tags: `v1.7.3`, `v1.7.3-beta1`

Set the same version in [`system/configuration/version`](system/configuration/version) and [`launcher/package.json`](launcher/package.json) before building.

## Signing keys

Updates are signed with the Ed25519 keypair used by this project.

- Private key: `ota-server/keys/herbos-ota-signing.key`. Keep this file on the release machine only. Git ignores it.
- Public key: [`system/configuration/ota-signing.pub`](system/configuration/ota-signing.pub). The ISO copies it to `/etc/herbos/ota-signing.pub`.

The TV image must never contain the private key. Anyone who can sign a manifest can offer a package that TVs will install. Protect the release machine, the GitHub account, and the private key with the same care.

The public key in the image must be the public half of that private key. `scripts/check-ota-keys.py` compares them. ISO builds, `issue-update.sh`, and manifest signing stop if the keys differ. A mismatch makes Software Updates fail with an Ed25519 verification error.

If you generate a new keypair, rebuild and reinstall the ISO. TVs already in the field keep the public key they shipped with, and they will reject packages signed by a different key.

The manifest `product` field must stay `HerbOS`. Installed TVs still check that value.

## One-time release machine setup

On the machine that publishes updates:

```sh
gh auth login
gh auth status
test -f ota-server/keys/herbos-ota-signing.key
python3 scripts/check-ota-keys.py --require-private
```

Enable immutable releases on the GitHub repository: **Settings → Releases → Enable release immutability**. After that, published assets and tags stay locked. Create the release as a draft, attach every asset, then publish.

Install the same host packages used to build the launcher and OTA archive. See the ISO section in [README.md](README.md).

## Publish an update to every TV

Do this from a clean checkout of the commit you intend to ship.

### 1. Set the version

Edit both files to the new version, for example `1.7.3`:

```sh
$EDITOR system/configuration/version
$EDITOR launcher/package.json
```

Write release notes, for example `docs/RELEASE-1.7.3.md`.

### 2. Build the update package

```sh
./scripts/build-launcher.sh
python3 scripts/prepare-jellyfin.py
python3 scripts/prepare-overlay.py
python3 scripts/prepare-mirror.py
python3 scripts/build-beta-ota.py
```

Confirm the archive:

```sh
ls -lh dist/1.7.3/herbos-1.7.3-amd64.tar.gz
(cd dist/1.7.3 && sha256sum -c herbos-1.7.3-amd64.tar.gz.sha256)
```

### 3. Sign the GitHub manifest

```sh
python3 scripts/publish-github-ota.py \
  dist/1.7.3/herbos-1.7.3-amd64.tar.gz \
  --version 1.7.3 \
  --channel stable \
  --min-version 1.5.0 \
  --name "HerbOS 1.7.3" \
  --notes-file docs/RELEASE-1.7.3.md
```

That command writes:

```text
dist/1.7.3/manifest.json
dist/1.7.3/herbos-1.7.3-amd64.tar.gz.sha256
```

Open `manifest.json` and confirm:

- `latest_version` is the new version
- `channel` is the channel you intend
- `package_url` is `https://github.com/DoctorCuber/HerbOS/releases/download/v1.7.3/herbos-1.7.3-amd64.tar.gz`
- `sha256` matches the archive
- `signature` is present

`--min-version` is the oldest installed version allowed to take this package. Raise it only when older TVs must install an intermediate release first.

### 4. Commit and tag the source

Commit the source that produced the package. Tag that commit with the same version the manifest uses:

```sh
git tag -a v1.7.3 -m "HerbOS 1.7.3"
git push origin HEAD
git push origin v1.7.3
```

The tag marks the source. The release assets carry the built package.

### 5. Publish the GitHub Release

Review the signed files, then upload:

```sh
python3 scripts/publish-github-ota.py \
  dist/1.7.3/herbos-1.7.3-amd64.tar.gz \
  --version 1.7.3 \
  --channel stable \
  --min-version 1.5.0 \
  --name "HerbOS 1.7.3" \
  --notes-file docs/RELEASE-1.7.3.md \
  --upload
```

For beta or development, pass `--channel beta` or `--channel development`. The upload marks those GitHub releases as prereleases so Stable TVs skip them.

If you prefer the GitHub website or `gh` directly, create the release for tag `v1.7.3` and attach the same three files. The asset names must match the signed manifest exactly, including `manifest.json`.

To attach a new installer ISO to the same release:

```sh
gh release upload v1.7.3 \
  dist/1.7.3/HerbOS-1.7.3-amd64.iso \
  dist/1.7.3/HerbOS-1.7.3-amd64.iso.sha256
```

Build that ISO with the steps in [README.md](README.md) before uploading it.

### 6. Verify the public assets

```sh
curl -fsSL https://github.com/DoctorCuber/HerbOS/releases/download/v1.7.3/manifest.json
curl -fsSL -o /tmp/herbos-1.7.3-amd64.tar.gz \
  https://github.com/DoctorCuber/HerbOS/releases/download/v1.7.3/herbos-1.7.3-amd64.tar.gz
sha256sum /tmp/herbos-1.7.3-amd64.tar.gz
```

The downloaded hash must match `sha256` in `manifest.json`. Then check one TV: **Settings → Software Updates → Check for updates**. The new version should appear, download, verify, install, and survive a restart.

After that release is public, every online HerbOS TV on that channel can see it at the next check.

## What the signed manifest contains

`scripts/publish-github-ota.py` signs these fields:

- `product`
- `channel`
- `latest_version`
- `minimum_supported_version`
- `architecture`
- `release_date`
- `release_name`
- `release_notes`
- `package_url`
- `package_size`
- `sha256`
- `mandatory`
- `reboot_required`

The TV recomputes the same canonical JSON and verifies `signature`. Changing any signed field after publishing invalidates the manifest. If a published file is wrong, ship a newer version with a newly signed manifest.

## Installer ISO and OTA package

These are different artifacts.

| Artifact | Used for |
| --- | --- |
| `HerbOS-<version>-amd64.iso` | First install, live USB, Proxmox, or replacing an old image |
| `herbos-<version>-amd64.tar.gz` | Updating a TV that already runs HerbOS |

An OTA package updates the launcher, runtime, and selected system files. It does not rewrite `/home`, Wi-Fi secrets, SSH keys, or `/etc/herbos/ota.conf`. A new ISO is still required when the installed image lacks the GitHub updater, or when the public signing key changes.

## Rollback and a bad release

On the TV, **Settings → Software Updates → Restore** returns the previous snapshot and asks for a restart. That undoes the last successful install on that TV.

The updater blocks downgrades, so a newly published older version leaves already-updated TVs on their current build. If a release is bad:

1. Stop recommending that release.
2. Build and publish a newer fixed version.
3. Tell people who already installed the bad build to Restore, or to install the fixed version when it appears.

Keep the previous known-good archive and notes until the new release has been checked on real hardware.

## Checklist before you publish

- Version matches in `system/configuration/version` and `launcher/package.json`
- Launcher tests and `pytest tests/` have been run
- The OTA archive checksum verifies
- `manifest.json` is signed with the production private key
- `package_url` points at the GitHub asset you are about to upload
- Channel, tag, and prerelease flag agree
- Release notes describe the user-visible change
- The private key is still absent from git and from the ISO
- One TV on the target channel can see, verify, install, and restore the build

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| TV says no release is published | No GitHub release yet, the release is still a draft, or Stable is looking at a prerelease-only channel |
| TV says GitHub is unreachable | The TV has no internet path to `api.github.com` or `github.com` |
| Signature verification failed | The manifest was edited after signing, signed with the wrong key, or `manifest.json` is missing |
| SHA-256 mismatch | The uploaded archive is not the file that was signed |
| Package URL refused | `package_url` does not point at `https://github.com/DoctorCuber/HerbOS/releases/download/...` |
| Cross-channel rejection | The TV channel and manifest `channel` differ |
| Downgrade blocked | The published version is older than the version on the TV |
| TV never sees GitHub | That install still runs the old updater or an old `ota.conf` |

GitHub allows 60 unauthenticated API requests per hour from one address. A TV checks a few times a day, which stays inside that limit. Avoid extra polling scripts on the TV.

## Security rules

- Keep the private signing key off GitHub, off the ISO, and off the TV.
- Publish only packages you built from the tagged source.
- Leave signature and hash checks enabled.
- Prefer immutable releases so a published asset cannot be swapped later.
- Treat GitHub as the download host. The TV still decides whether a package is authentic.

HerbOS updates reach every TV the same way: one signed GitHub Release, one public repository, and the same verification on each device.
