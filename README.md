![HerbOS logo](assets/branding/herbos-logo.png)

# HerbOS · Turn a spare PC into a smart TV

Plug a 64-bit Intel or AMD PC into a television over HDMI. Boot HerbOS from USB, scan the QR code on Home, and use a phone as the remote. The remote runs in the phone browser. A USB keyboard, compatible TV remote, wired Xbox 360 controller, or HDMI-CEC remote can drive the same interface.

HerbOS is a remote-first television system. Every Home screen, Settings panel, and supported app is meant to be used from the couch with directional keys, OK, Back, and Home.

**Source:** [github.com/DoctorCuber/HerbOS](https://github.com/DoctorCuber/HerbOS) · **Install:** [USB and Proxmox guide](docs/INSTALL.md) · **Updates:** [VersionControl.md](VersionControl.md)

## What HerbOS is

HerbOS turns a spare x86-64 computer into a living-room TV. It uses Debian 13 and a React launcher. The project code is [MIT licensed](LICENSE). Streaming services may require their own subscriptions.

| On the TV | What you can do |
| --- | --- |
| Watch | Open YouTube, Netflix, Prime Video, Disney+, and other catalog apps. Play local or server media in Jellyfin, Kodi, or Plex. Mirror a Mac, iPhone, or iPad. |
| Browse | Open the Browser app in Brave and move through pages with the remote. |
| Control | Use a USB remote, keyboard, phone, wired Xbox 360 pad, or HDMI-CEC TV remote. Type with the on-screen keyboard or a hardware keyboard. |
| Set up | Join Wi-Fi, arrange Home apps, choose HDMI audio, pair phones, and manage SSH, Tailscale, and software updates from Settings. |
| Update | Check GitHub Releases from **Settings → Software Updates**, install a signed package, and restore the previous snapshot if needed. |

The ISO excludes Widevine. After the TV is online, HerbOS downloads Google's content decryption module and turns Chromium protected playback on. Settings can reinstall Widevine later.

## Hardware

Use a 64-bit Intel or AMD PC with at least 2 GB of RAM. Connect the display over HDMI. A USB keyboard is enough for first boot. For a virtual machine, follow the Proxmox steps in the [installation guide](docs/INSTALL.md) and attach a new virtual disk.

## Try it or install it

1. Build the installer ISO with the steps below, or download a published ISO from [GitHub Releases](https://github.com/DoctorCuber/HerbOS/releases) when one is attached.
2. Verify the ISO checksum before writing it to USB.
3. Follow the [USB guide](docs/INSTALL.md#make-a-bootable-usb) and boot the live session. **Flashing erases the USB drive. Back up the target disk before installing.**
4. Choose **Try live** to check picture, sound, and navigation. Choose **Install** only after the confirmation screen shows the correct disk.
5. On Home, scan the QR code with a phone on the same trusted network, or use a keyboard or remote.

The current source version is **1.7.3**. After a GitHub-capable image is installed, later versions arrive through Software Updates. Read [VersionControl.md](VersionControl.md) for the release process that reaches every HerbOS TV.

## New in 1.7.3

Installed laptop and TV boot shows only the HerbOS splash from power-on until Home. USB live media can still show the Try live and Install menu. Quick controls work from the overlay, including switching audio outputs. A 1.7.3 image is treated as working only after the automated suite and an installed VM pass described in [docs/RELEASE-1.7.3.md](docs/RELEASE-1.7.3.md).

## New in 1.7.2

Live and installed boots show an animated HerbOS startup screen instead of the kernel console. After the TV is online, HerbOS looks up the public IP location, sets the timezone, and uses that city for weather and the Home readout. Settings can still save a city by hand or return to automatic location. Location lookup sends the TV public IP to the geolocation service.

## New in 1.7.1

The installer and live session start without the leftover RLTV login hook that restarted the TV session in a loop.

## New in 1.7.0

TV apps and launcher screens keep remote scrolling and hide the desktop scrollbar that used to sit on the right of the picture.

This tree also includes the HerbOS identity, Brave as the Browser app, Widevine protected playback, wired Xbox 360 controller mapping, display mirroring, Wi-Fi setup, Tailscale login from Settings, and GitHub Release updates.

## New in 1.6.4

Plug in a second monitor, TV, or projector and HerbOS shows the same picture on every connected display. The image is scaled to fit each screen. Hot-plugging keeps the mirror. Unplugging the extra display leaves the remaining screen on the normal full-screen layout.

## How HerbOS works

### Boot and session

The installer ISO is a live Debian image with **Try live** and **Install** entries. After installation, the computer boots HerbOS as the `herbos` user and starts a Wayland session. The session loads display and input modules, starts the Xbox 360 mapper when that helper is present, and launches the kiosk compositor.

The [session script](system/wayland/herbos-session.sh) keeps the TV in the launcher. The [watchdog](system/scripts/herbos-watchdog.sh) restarts the session if the interface exits unexpectedly.

### Home and apps

The [launcher](launcher/src/App.tsx) draws Home, search, the watchlist, and Settings. The [app catalog](launcher/src/services/appCatalog.ts) lists the built-in apps:

- TV and web apps: YouTube, Netflix, Prime Video, ESPN, Disney+, HBO Max, Hulu, Peacock, JioHotstar, Spotify, SonyLIV, Plex, Browser
- Native apps: Jellyfin, Kodi, Screen Mirroring

The [app manager](system/app-adapter/herbos_app_manager.py) and [launch script](system/scripts/herbos-launch-app) start the selected app. Streaming sites open in Chromium with the [TV browser extension](system/app-adapter/chromium-tv-extension), which adapts pages to remote keys. The Browser app opens in Brave. Jellyfin and Kodi run as native players. Screen Mirroring receives AirPlay from Apple devices on the same network.

Search can open a title in a provider. **Search → Watchlist** stores titles to watch later.

### Input

HerbOS is built for a 10-foot interface.

1. A USB keyboard or HID remote sends arrow keys, Enter, Back, and media keys through Wayland to the launcher.
2. The [navigation engine](launcher/src/navigation/NavigationEngine.ts) moves focus.
3. The [input manager](system/input-manager) handles volume, mute, Home, and power keys.
4. HDMI-CEC lets a TV remote send the same actions when the hardware supports it.
5. A wired Xbox 360 controller is mapped to D-pad, OK, Back, and Home.
6. The [phone remote](docs/PHONE-REMOTE.md) pairs from the Home QR code and sends D-pad, keyboard, trackpad, and voice-style commands over the local network.
7. The [on-screen keyboard](launcher/src/keyboard/OnScreenKeyboard.tsx) appears for text fields. A hardware keyboard can type into the same fields.

Home always returns to the launcher. Long-press OK opens the global overlay so an app cannot trap the remote.

### Phone remote

Connect the phone and TV to the same trusted network. Scan the QR code on Home. The TV serves the remote locally. Use it only on a trusted LAN, and keep pairing codes out of screenshots. The [phone remote guide](docs/PHONE-REMOTE.md) covers pairing, trackpad, keyboard, and disconnecting a device.

### Settings

**Settings** is organized for a remote:

| Panel | Purpose |
| --- | --- |
| Display | Clock, motion, text size, weather, sleep timer, and extra displays |
| Audio | HDMI or local speakers, volume behavior |
| Screensaver | Idle clock and timeout |
| Network | Ethernet, Wi-Fi scan, and join |
| Remote & Accessories | Phone remote, CEC, and Xbox 360 controllers |
| Applications | Home app order and visibility |
| Streaming | YouTube and other playback options |
| Connectivity | Phone pairing and TV name |
| Smart Home | Home Assistant connection |
| Performance | Resource and network status |
| System | Language, overview, SSH remote access, Tailscale |
| Software Updates | Channel, check, download, install, restore |
| Diagnostics | Hardware and service status |

Language can be English or हिन्दी under **Settings → System → Overview**. Hindi covers the main navigation and display controls.

### Network and remote access

Ethernet works as soon as the cable is connected. Wi-Fi is set up from **Settings → Network**. Tailscale can be installed and signed in from **Settings → System** so the TV is reachable from other Tailscale devices.

SSH starts disabled. Open **Settings → System → Remote Access**, set a password, then enable SSH. An update keeps the existing password.

### Software updates

Installed TVs read signed assets from [DoctorCuber/HerbOS releases](https://github.com/DoctorCuber/HerbOS/releases). The [OTA client](system/ota/herbos_ota_engine.py) downloads `manifest.json`, checks the Ed25519 signature against the [public key](system/configuration/ota-signing.pub) baked into the image, downloads the matching `.tar.gz`, and checks SHA-256. The [apply helper](system/scripts/herbos-ota-apply) installs the package, keeps user data, and can restore the previous snapshot. Release and ISO builds refuse to continue if that public key does not match the private signing key.

Open **Settings → Software Updates**, choose **Stable**, **Beta**, or **Development**, then check, download, install, and restart. Auto-check runs about every six hours while playback is idle.

A complete publishing guide is in [VersionControl.md](VersionControl.md).

## Follow a button press

1. The input device produces a key, CEC event, Xbox mapping, or phone command.
2. The navigation engine decides where focus moves.
3. The launcher renders Home or Settings, or the app manager starts the selected app.
4. Inside a web app, the TV browser extension turns the same keys into page navigation.

## Run the launcher locally

Use a current Node.js installation and npm. From the repository root:

```sh
cd launcher
npm ci
npm run dev
```

Open [localhost on port 5173](http://127.0.0.1:5173). The browser preview uses sample data when the TV services are unavailable. Hardware integration requires the Debian environment.

To build and run the launcher tests:

```sh
npm run build
NODE_OPTIONS=--no-experimental-webstorage npm test
```

The Web Storage flag lets Vitest use jsdom storage on newer Node versions.

System tests:

```sh
pytest tests/
```

## What the repository includes

The [installer](installer), [build scripts](scripts), [system services](system/services), and [tests](tests) sit beside the runtime source. Signing secrets stay out of git. The public verification key is [`system/configuration/ota-signing.pub`](system/configuration/ota-signing.pub). The matching private key belongs only on the machine that publishes updates.

The optional uBlock Origin Lite bundle comes from [its upstream project](https://github.com/gorhill/uBlock). The launcher looks for its manifest in `system/app-adapter/ublock-origin-lite/` and works without it.

## Make the ISO image

The installer ISO is a live Debian image with **Try live** and **Install** boot entries. Build it on Debian 13 amd64 as root. ISO creation writes timestamps into the image, so two builds of the same tree can have different checksums. Publish the SHA-256 of the image you distribute.

1. Install the host packages:

```sh
./scripts/install-dependencies.sh
sudo apt-get install -y meson ninja-build cmake build-essential pkg-config \
  libwlroots-dev libwayland-dev libxkbcommon-dev libgstreamer1.0-dev \
  libgstreamer-plugins-base1.0-dev libplist-dev libssl-dev
```

2. Use the pinned 1.6.4 base ISO and confirm its checksum:

```sh
echo "096286187bce25523e6cb02b3adbcdbf7a3db9bba8a52ffcdd9565b67d8bc13f  dist/base/HerbOS-1.6.4-amd64.iso" | sha256sum -c
```

3. Set the same version in [`system/configuration/version`](system/configuration/version) and [`launcher/package.json`](launcher/package.json). Then build the launcher, runtime, and update archive:

```sh
./scripts/build-launcher.sh
python3 scripts/prepare-jellyfin.py
python3 scripts/prepare-overlay.py
python3 scripts/prepare-mirror.py
python3 scripts/build-beta-ota.py
```

The archive and checksum land in `dist/<version>/`:

```text
dist/1.7.3/herbos-1.7.3-amd64.tar.gz
dist/1.7.3/herbos-1.7.3-amd64.tar.gz.sha256
```

4. Build the installer. The version must be a stable `X.Y.Z` value, and `dist/<version>/HerbOS-<version>-amd64.iso` must not already exist:

```sh
sudo ./scripts/build-stable-iso.sh dist/base/HerbOS-1.6.4-amd64.iso
```

5. Confirm the output:

```sh
ls -lh dist/1.7.3/HerbOS-1.7.3-amd64.iso dist/1.7.3/HerbOS-1.7.3-amd64.iso.sha256
(cd dist/1.7.3 && sha256sum -c HerbOS-1.7.3-amd64.iso.sha256)
```

Write that ISO to USB or attach it in Proxmox with the [installation guide](docs/INSTALL.md). **Flashing a USB drive erases it. Installation can erase the target disk.** Try the live session first, then install only after you confirm the disk name and capacity.

To publish that build as an over-the-air update for installed TVs, follow [VersionControl.md](VersionControl.md).

## Help and hardware reports

Read the [beginner guide](docs/BEGINNER-GUIDE.md), [phone remote guide](docs/PHONE-REMOTE.md), and [hardware test sheet](docs/HARDWARE-TESTING.md). Display, language, weather, watchlist, and sleep-timer details are in [community features](docs/COMMUNITY-FEATURES.md).

When you report a problem, include the HerbOS version, PC model, display connection, input device, and steps to reproduce. Keep passwords, pairing codes, and private screenshots out of public issues.

## License

HerbOS project code is available under the [MIT License](LICENSE). Third-party software, fonts, services, names, and logos retain their respective licenses and ownership. The [Manrope font license](launcher/public/fonts/Manrope-OFL.txt) accompanies the font. Streaming providers control their own services, playback requirements, and subscriptions.
