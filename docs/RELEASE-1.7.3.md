# HerbOS 1.7.3 Stable

Installed laptop and TV boot shows only the HerbOS splash from power-on until Home. USB live media can still show the Try live and Install menu. Installed GRUB stays hidden, and the kernel command line uses splash-only quiet boot with serial logging kept. Plymouth starts from the initrd with the HerbOS theme and stays up until the kiosk compositor is ready. ISO and OTA builds fail if the rebuilt initrd is missing Plymouth, the HerbOS theme, or `plymouthd.conf`. OTA splash setup fails if `update-grub` or `update-initramfs` fails.

Quick controls work from the overlay, including audio output switching. The audio switch uses the same 10 second timeout as Settings and shows the backend message when a switch fails. Telemetry lists the same outputs Settings uses. A switch is skipped when fewer than two outputs exist. After a successful switch, the overlay label and telemetry refresh. Every Quick controls button is meant to work with mouse click and with D-pad plus OK: Home, Settings, Screensaver, volume down, mute, volume up, audio switch, brightness, Light, Dark, Auto, wallpaper, CEC wake, CEC standby, CEC mute, Restart, and Power off.

A laptop can take 1.7.3 only after the installed VM boot is splash-only and the software pass below has been run on that image. This source bump does not publish a GitHub Release, ISO, or OTA package.

## Test plan

Run these checks before calling splash or Quick controls working. Do not treat source inspection, jsdom, or serial logs alone as proof.

### Automated tests

Before the ISO build:

- `cd launcher && NODE_OPTIONS=--no-experimental-webstorage npm test`
- `pytest tests/`
- Launcher tests for every Quick controls action, including a mocked delayed audio switch that previously timed out
- Backend tests for cycling two outputs and for refusing a no-op cycle when only one output exists

### Virtual machine boot proof

Install `qemu-system-x86` and use KVM. Build a 1.7.3 ISO, install it to a blank disk, then boot the installed disk.

1. Capture the VM display from power-on through Home.
2. Fail if any frame shows GRUB text, kernel logs, a login prompt, or a blinking cursor.
3. Pass only if the first visible frames are the HerbOS splash and the next UI is Home.

### Software pass on the installed VM

Use mouse and keyboard the way a laptop user would:

- Home tiles, app order, favorites, night-mode button, Controls button
- Apps grid and launching at least one catalog app if the VM has network; otherwise confirm the launch request and Home return
- Search, on-screen keyboard, hardware keyboard entry, watchlist add and remove
- Settings categories: Display, Screensaver, Audio, Network, Remote, System, Applications, Streaming, Connectivity, Smart Home, Performance, Updates, Diagnostics
- Display: theme, wallpapers, brightness, night schedule, sleep timer
- Audio: volume, mute, navigation sounds, refresh, and output switch with two Pulse null sinks created in the guest so a real default-sink change can be observed
- Settings → Audio: choosing a listed output actually changes the default sink
- Network: ethernet status and Wi-Fi scan result or an honest empty or unavailable state
- Updates: check-for-updates UI responds without a signature error
- Quick controls: every button listed above, with mouse click and with D-pad plus OK. Restart and Power off are asserted through the API in the VM test harness so the VM is not powered down during the click pass
- Screensaver preview and wake
- Phone remote overlay if it can be opened in the VM

Record hardware-only checks that a VM cannot prove, such as HDMI-CEC to a real TV, DDC brightness, and a real Wi-Fi radio, as not tested.

## Update and recovery

On HerbOS 1.5.0 or later, open **Settings → Software Updates**, choose **Stable**, check for updates, install 1.7.3 and restart. To roll back, select **Restore** for the previous snapshot and restart.

For a new installation, follow the [USB and Proxmox guide](INSTALL.md). Verify the ISO checksum and back up the target disk before installing. Installation can erase the disk. The ISO excludes Widevine. After the TV is online, HerbOS can download Google's content decryption module.
