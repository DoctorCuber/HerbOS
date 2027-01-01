# HerbOS 1.7.2 Stable

Live and installed boots show an animated HerbOS startup screen instead of the kernel console. After the TV is online, HerbOS sets the timezone from the public IP location and uses that city for weather and the Home readout. Settings can still save a city by hand or return to automatic location. Location lookup sends the TV public IP to the geolocation service.

## Update and recovery

On HerbOS 1.5.0 or later, open **Settings → Software Updates**, choose **Stable**, check for updates, install 1.7.2 and restart. To roll back, select **Restore** for the previous snapshot and restart.

For a new installation, follow the [USB and Proxmox guide](INSTALL.md). Verify the ISO checksum and back up the target disk before installing. Installation can erase the disk. The ISO excludes Widevine. After the TV is online, HerbOS can download Google's content decryption module.
