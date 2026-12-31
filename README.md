# RLTV OS · Turn a spare PC into a smart TV

Plug a 64-bit Intel or AMD PC into your TV over HDMI. Boot RLTV from USB, scan the QR code on Home and use your phone as the remote. It runs in your phone’s browser. You can even type a search instead of picking letters with the D-pad.

> **[Join the RLTV 2.0 HORIZON early test →](https://rltv.rishabhslab.in/test/?src=github)**
>
> Got a spare x86-64 PC or VM? Help test setup, mirroring, audio and the phone remote. Confirm your email to join the list. Private build invitations go out separately. Please keep email addresses out of public issues.

**[Try the interactive demo](https://rltv.rishabhslab.in/#demo)** · [Download 1.6.3 Stable](https://github.com/Rishabhbhasintopic/rltv-os/releases/tag/v1.6.3) · [Install from USB or in Proxmox](docs/INSTALL.md)

[![RLTV OS 1.6.3 Stable. A mini PC connected to a television. Open the interactive launcher demo.](docs/rltv-preview.jpg)](https://rltv.rishabhslab.in/#demo)

**Want to save this build for the weekend?** Click **Star** at the top of this page. If you try it, [share your hardware results](https://github.com/Rishabhbhasintopic/rltv-os/issues/new?template=hardware.yml) so the next person with the same PC knows what to expect.

## What you can use today

| On your TV | In 1.6.3 Stable |
| --- | --- |
| Watch | Open Jellyfin and Kodi natively, mirror your screen or launch streaming sites in Chromium. |
| Control | Use a USB remote or a [phone with a D-pad, keyboard and trackpad](docs/PHONE-REMOTE.md). Adjust sensitivity or swipe faster to cover more distance. |
| Set up | Arrange apps on Home, choose HDMI audio or built-in speakers, and manage SSH from Settings. |
| Update | Install signed updates from Settings and restore the previous snapshot if needed. |

RLTV uses Debian 13 and a React launcher. The project code is [MIT licensed](LICENSE). Streaming services may require subscriptions. The ISO excludes Widevine, so some protected content may be unavailable.

### Try it without installing

Use the [browser demo](https://rltv.rishabhslab.in/#demo) to explore the launcher with the arrow keys. The demo uses sample content. To test playback on your hardware, use a spare x86-64 PC with at least 2 GB of RAM.

1. Download the [1.6.3 amd64 ISO](https://github.com/Rishabhbhasintopic/rltv-os/releases/download/v1.6.3/RL-TV-OS-1.6.3-amd64.iso) and [verify its checksum](docs/INSTALL.md#check-your-download).
2. Follow the [USB guide](docs/INSTALL.md#make-a-bootable-usb) and boot the live session. **Flashing erases the USB drive. Back up the target disk before installing.**
3. Connect your phone to the same trusted network as the TV and scan the code on Home. [Watch the phone remote in 30 seconds](https://www.youtube.com/shorts/TavB8YGLOfo) or [read the pairing guide](https://rltv.rishabhslab.in/watch/phone-remote/).

Already on 1.5.0 or later? Open **Settings → Software Updates → Stable** and check for 1.6.3. [Read the upgrade and recovery notes](docs/RELEASE-1.6.3.md) · [Browse all versions](https://rltv.rishabhslab.in/releases/)

## New in 1.6.3

Save titles in **Search → Watchlist**, choose **English** or **हिन्दी** under
**Settings → System → Overview**, and adjust the Home clock, motion, text size,
weather and TV sleep timer in **Settings → Display**.
[See what changed and how to update](docs/RELEASE-1.6.3.md).

## Coming soon · RLTV 2.0 HORIZON

[Watch the 32-second teaser](https://youtu.be/WGQEyzuWMa8) for Continue Watching, private listening through your phone, Live TV, USB and network media, and animated Pixel Buddies. [Explore the preview](https://rltv.rishabhslab.in/#horizon). The public source and stable download are still **1.6.3**.

## Help improve RLTV

New here? Read the [beginner guide](docs/BEGINNER-GUIDE.md) or use the
[hardware and remote test sheet](docs/HARDWARE-TESTING.md) to report results.
See [community display and media controls](docs/COMMUNITY-FEATURES.md) for
weather, watchlist, display preferences and the TV sleep timer.

- **Testers** can [report a working setup or a problem](https://github.com/Rishabhbhasintopic/rltv-os/issues/new?template=hardware.yml). Keep private information and pairing codes out of screenshots.
- **Developers** can [run the launcher locally](#run-the-launcher-locally), trace a button press below and [open a pull request](CONTRIBUTING.md).
- **Homelab builders** can [share the browser demo](https://rltv.rishabhslab.in/#demo) with someone who has a spare PC.

<details>
<summary>Earlier videos · RLTV OS 1.5 Beta 2</summary>

<a href="https://youtu.be/qfGC5WWodf0"><img src="https://rltv.rishabhslab.in/videos/rltv-os-1-5.jpg" alt="Play the RLTV OS 1.5 Beta 2 tour on YouTube" width="72%"></a>
<a href="https://www.youtube.com/shorts/EuGIS0XrKm8"><img src="https://rltv.rishabhslab.in/videos/rltv-shorts.jpg" alt="Watch the vertical tour on YouTube Shorts" width="22.8%"></a>

[**Watch on YouTube**](https://youtu.be/qfGC5WWodf0) · [Watch the Short](https://www.youtube.com/shorts/EuGIS0XrKm8) · [Rishabh’s Lab channel](https://www.youtube.com/@RishabhsLab) · [Try the interactive demo](https://rltv.rishabhslab.in/)

</details>



## Follow a button press

1. The [input manager](system/input-manager) handles remote buttons. The [navigation engine](launcher/src/navigation/NavigationEngine.ts) decides where focus moves.
2. The [launcher](launcher/src/App.tsx) renders Home, app previews and settings. The [on-screen keyboard](launcher/src/keyboard/OnScreenKeyboard.tsx) handles typing with the remote.
3. The [app manager](system/app-adapter/rltv_app_manager.py) and [launch script](system/scripts/rltv-launch-app) start apps. The [TV browser extension](system/app-adapter/chromium-tv-extension) adapts web interfaces to remote input.

## Inspect an update

The [OTA client](system/ota/rltv_ota_engine.py) checks the release manifest, verifies the signature against a [public key](system/configuration/ota-signing.pub) and checks the downloaded package. The [apply helper](system/scripts/rltv-ota-apply) manages installation and rollback. The [update server](ota-server) and [recovery tests](scripts/verify-beta-ota.py) are included.

The [1.6.3 release](https://github.com/Rishabhbhasintopic/rltv-os/releases/tag/v1.6.3) includes separate SHA-256 files for the installer and OTA archive. Verify the [installer ISO](docs/INSTALL.md#check-your-download) and the [OTA archive](https://github.com/Rishabhbhasintopic/rltv-os/releases/download/v1.6.3/rltv-os-1.6.3-amd64.tar.gz.sha256) against their respective checksums.

To build and publish a new update from this checkout, follow [Issue an update](#issue-an-update). To produce a bootable installer, follow [Make the ISO image](#make-the-iso-image).

## Run the launcher locally

Use a current Node.js installation and npm. From the repository root, run the following commands.

```sh
cd launcher
npm ci
npm run dev
```

Open [localhost on port 5173](http://127.0.0.1:5173). The browser preview uses sample data when the TV services are unavailable. Hardware integration requires the Debian environment.

To build and run the launcher tests from the same directory, use the following commands.

```sh
npm run build
NODE_OPTIONS=--no-experimental-webstorage npm test
```

The Web Storage flag lets Vitest use jsdom storage on newer Node versions.

## What the snapshot includes

The [installer](installer), [build scripts](scripts), [system services](system/services) and [tests](tests) accompany the runtime source. The optional uBlock Origin Lite bundle is available separately from [its upstream project](https://github.com/gorhill/uBlock). The development checkout used version `2026.1127.1828`. The launcher checks for its manifest in `system/app-adapter/ublock-origin-lite/` and works without it.

This snapshot omits private development history, lab configuration, deployment state, signing secrets, old website builds and test screenshots. It replaces machine-specific paths and network addresses with portable defaults. The development QEMU and Compose examples bind to localhost.

## Issue an update

Installed TVs receive updates over HTTPS from the OTA server named in [`system/configuration/ota.conf`](system/configuration/ota.conf). The TV checks a signed manifest, downloads `rltv-os-<version>-amd64.tar.gz`, verifies the SHA-256 and Ed25519 signature, then installs the package. Profiles, Wi-Fi, SSH keys and other local state stay in place.

On a TV that is already running 1.5.0 or later:

1. Open **Settings → Software Updates**.
2. Choose the channel that matches the release: **Stable**, **Beta** or **Development**.
3. Choose **Check for updates**, then **Download update** and **Install update**.
4. Restart when the TV asks. To undo that update, choose **Restore** for the previous snapshot and restart.

A clean USB install has no previous snapshot. Rollback cannot undo a disk installation.

### Build the update package

Use a Debian 13 amd64 host with network access and at least 10 GiB free. From the repository root:

```sh
./scripts/install-dependencies.sh
sudo apt-get install -y meson ninja-build cmake build-essential pkg-config \
  libwlroots-dev libwayland-dev libxkbcommon-dev libgstreamer1.0-dev \
  libgstreamer-plugins-base1.0-dev libplist-dev libssl-dev
```

Set the same version in [`system/configuration/version`](system/configuration/version) and [`launcher/package.json`](launcher/package.json). Stable releases use `X.Y.Z`. Beta releases use `X.Y.Z-betaN` or `X.Y.Z-beta.N`. Then prepare the runtime and build the unsigned archive:

```sh
./scripts/build-launcher.sh
python3 scripts/prepare-jellyfin.py
python3 scripts/prepare-overlay.py
python3 scripts/prepare-mirror.py
python3 scripts/build-beta-ota.py
```

The archive and checksum land in `dist/<version>/`:

```text
dist/1.6.4/rltv-os-1.6.4-amd64.tar.gz
dist/1.6.4/rltv-os-1.6.4-amd64.tar.gz.sha256
```

`build-beta-ota.py` writes an unsigned package. The TV accepts the update only after the matching private key signs the manifest.

### Sign and publish the update

The repository includes the OTA public key. It does not include the private signing key. Keep that private key on the release host only.

This fork trusts [`system/configuration/ota-signing.pub`](system/configuration/ota-signing.pub) and fetches updates from `https://herbos.duckdns.org`. New installs pick up that URL and public key from the rebuilt ISO.

To run your own update server for this fork:

1. Generate a new keypair and copy the public key into both TV and server locations.
2. Point `OTA_BASE_URL` in `system/configuration/ota.conf` at your HTTPS hostname. The TV refuses plain HTTP.
3. Rebuild the ISO so new installs embed the new URL and public key. TVs already installed from another image keep the URL and key they were shipped with until they receive an update that changes those files.

```sh
cd ota-server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python cli/rltv_ota_cli.py keygen
cp keys/rltv-ota-signing.pub ../system/configuration/ota-signing.pub
```

Start the server behind HTTPS. The Compose file binds the app to localhost:

```sh
cd ota-server
docker compose up -d --build
```

Publish the archive from the same `ota-server` directory. Set `RLTV_OTA_PUBLIC_URL` to the HTTPS URL TVs will use:

```sh
export RLTV_OTA_PUBLIC_URL=https://updates.example.com
.venv/bin/python cli/rltv_ota_cli.py publish \
  ../dist/1.6.4/rltv-os-1.6.4-amd64.tar.gz \
  --version 1.6.4 \
  --channel stable \
  --min-version 1.5.0 \
  --name "HerbOS 1.6.4" \
  --notes-file ../docs/RELEASE-1.6.4.md
```

Use `--channel beta` or `--channel development` for those tracks. List what the server is offering, inspect one release, or move a channel back to an earlier published version with:

```sh
.venv/bin/python cli/rltv_ota_cli.py releases --channel stable
.venv/bin/python cli/rltv_ota_cli.py release-info 1.6.4 --channel stable
.venv/bin/python cli/rltv_ota_cli.py rollback 1.6.2 --channel stable
```

After publishing, check `https://updates.example.com/api/v1/ota/stable/manifest.json`. Then on a TV, open **Settings → Software Updates**, select the same channel and install the new version.

Optional recovery check against a previous OTA archive. Run it as a normal user:

```sh
python3 scripts/verify-beta-ota.py /path/to/rltv-os-1.6.2-amd64.tar.gz 1.6.2
```

## Make the ISO image

The installer ISO is a live Debian image with **Try live** and **Install** boot entries. Build it on Debian 13 amd64 as root after the update package exists. ISO creation writes timestamps into the image, so two builds of the same tree can have different checksums. Publish the SHA-256 of the image you distribute.

1. Install the same host packages used for the update package.
2. Download the pinned 1.5.0-r2 base ISO and confirm its checksum:

```sh
curl -LO https://github.com/Rishabhbhasintopic/rltv-os/releases/download/v1.5.0/RL-TV-OS-1.5.0-r2-amd64.iso
echo "871dd120e72e3a8a24e0265e75a1d70cb9bb2a0b5dc39c8107fad874074401d2  RL-TV-OS-1.5.0-r2-amd64.iso" | sha256sum -c
```

3. Build the launcher, runtime and OTA archive as in [Issue an update](#issue-an-update). The ISO script reads `dist/<version>/rltv-os-<version>-amd64.tar.gz` and its `.sha256` file.
4. Build the installer. The version must be a stable `X.Y.Z` value, and `dist/<version>/RL-TV-OS-<version>-amd64.iso` must not already exist:

```sh
sudo ./scripts/build-stable-iso.sh /path/to/RL-TV-OS-1.5.0-r2-amd64.iso
```

5. Confirm the output:

```sh
ls -lh dist/1.6.3/RL-TV-OS-1.6.3-amd64.iso dist/1.6.3/RL-TV-OS-1.6.3-amd64.iso.sha256
(cd dist/1.6.3 && sha256sum -c RL-TV-OS-1.6.3-amd64.iso.sha256)
```

Write that ISO to USB or attach it in Proxmox with the [installation guide](docs/INSTALL.md). **Flashing a USB drive erases it. Installation can erase the target disk.** Try the live session first, then install only after you confirm the disk name and capacity.

The ISO excludes Widevine. Some protected streams stay unavailable until Widevine is installed from Settings on the TV.

## License

RLTV OS project code is available under the [MIT License](LICENSE). Third-party software, fonts, services, names and logos retain their respective licenses and ownership. The [Manrope font license](launcher/public/fonts/Manrope-OFL.txt) accompanies the font. Streaming providers control their own services, playback requirements and subscriptions.
