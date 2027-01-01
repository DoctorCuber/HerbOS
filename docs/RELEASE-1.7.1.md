# HerbOS 1.7.1 Stable

The installer and live session start cleanly. A leftover RLTV login hook no longer restarts the TV session in a loop.

## Update and recovery

On HerbOS 1.5.0 or later, open **Settings → Software Updates**, choose **Stable**, check for updates, install 1.7.1 and restart. To roll back, select **Restore** for the previous snapshot and restart.

For a new installation, follow the [USB and Proxmox guide](INSTALL.md). Verify the ISO checksum and back up the target disk before installing. Installation can erase the disk. The ISO excludes Widevine. After the TV is online, HerbOS can download Google's content decryption module.
