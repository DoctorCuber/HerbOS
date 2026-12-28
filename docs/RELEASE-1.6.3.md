# RLTV OS 1.6.3 Stable

Save a film for later with **Search → Watchlist**. Enter a title, choose its app and add an optional note. Switch between **Up next**, **Watched** and **All**. Open takes you to the app and passes the title to providers that support search.

## Make the TV easier to read

- **Settings → Display** groups the 12/24-hour Home clock, reduced motion, text size, Home weather and temperature units. The screensaver keeps its own clock format.
- **Settings → System → Overview → Language** offers English and हिन्दी. Hindi covers the main navigation and the new display controls. Other screens and external apps may still appear in English.
- **Settings → Display → TV sleep timer** sends a standby request after 15, 30, 60, 90 or 120 minutes. Choose **Off** to cancel. The timer lasts for the current launcher session and needs a compatible HDMI-CEC TV.

## Update and recovery

On RLTV OS 1.5.0 or later, open **Settings → Software Updates**, choose **Stable**, check for updates, install 1.6.3 and restart. To roll back, select **Restore** for the previous snapshot and restart.

For a new installation, follow the [USB and Proxmox guide](https://github.com/Rishabhbhasintopic/rltv-os/blob/v1.6.3/docs/INSTALL.md). Verify the ISO checksum and back up the target disk before installing. Installation can erase the disk. The ISO excludes Widevine, so some protected content may be unavailable.

Thanks to [Harasis Kaur](https://github.com/harasisk2252-prog) for the timer, display options, language, weather, Watchlist, tests and guides in [#1](https://github.com/Rishabhbhasintopic/rltv-os/pull/1), [#2](https://github.com/Rishabhbhasintopic/rltv-os/pull/2) and [#3](https://github.com/Rishabhbhasintopic/rltv-os/pull/3).
