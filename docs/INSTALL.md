# Install HerbOS 1.7.2

Build the installer with the [README](../README.md), or download `HerbOS-1.7.2-amd64.iso` from [GitHub Releases](https://github.com/DoctorCuber/HerbOS/releases) when that asset is published. Compare the ISO with the matching `.sha256` file from the same release or build folder.

Already on HerbOS 1.5.0 or later? Open **Settings → Software Updates** to keep your profiles and settings.

You can prepare the USB on Windows, Linux or macOS. The target needs a 64-bit Intel or AMD processor and at least 2 GB of RAM. A Mac with Apple silicon can prepare the USB for an x86-64 PC. This image does not boot natively on Apple silicon.

## Check your download

The filename should be `HerbOS-1.7.2-amd64.iso`. Run the command for your platform from the folder containing the ISO, then compare the result with the published SHA-256. If it differs, download or rebuild the ISO before writing anything.

| Platform | Command |
| --- | --- |
| Windows PowerShell | `(Get-FileHash .\HerbOS-1.7.2-amd64.iso -Algorithm SHA256).Hash` |
| Linux | `sha256sum HerbOS-1.7.2-amd64.iso` |
| macOS | `shasum -a 256 HerbOS-1.7.2-amd64.iso` |

## Make a bootable USB

**Use a spare USB drive of at least 2 GB. Flashing erases it. Back up your target computer before installing.** Unplug unrelated storage devices so the correct drive is easy to identify.

### Windows with Rufus

1. Open [Rufus](https://rufus.ie/en/) and select the USB drive under **Device**. Double-check the capacity.
2. Choose **Disk or ISO image** in **Boot selection**, click **SELECT**, then open the 1.7.2 ISO.
3. Click **START**. If Rufus offers a choice between ISO and DD modes, choose **DD Image mode** to preserve the disk layout. Confirm only after checking the selected USB drive.
4. Wait for **READY**, then safely eject the drive. If Windows offers to format the written drive, cancel that prompt.

[Read the Rufus FAQ](https://github.com/pbatard/rufus/wiki/FAQ)

### Linux or macOS with balenaEtcher

1. Download [balenaEtcher](https://etcher.balena.io/) for the computer you are using to create the USB.
2. Open Etcher, choose **Flash from file** and select the 1.7.2 ISO.
3. Choose **Select target**, check the USB name and capacity, then click **Flash!** Approve the operating system prompt if requested.
4. Wait for writing and validation to finish, then eject the USB. If macOS offers to initialize the drive, choose **Eject** instead.

### Boot the PC

Connect the display and a USB keyboard or compatible remote. Insert the USB, power on the computer and open its one-time boot menu. Select the USB drive. Choose **Try live** to check picture, sound and navigation without installing. Reboot from USB and choose **Install** when ready.

## Proxmox VE

Use a virtual machine. You can mount the ISO directly without a USB drive.

1. Select your node, open storage that supports ISO images (usually **local**), then select **ISO Images → Upload**. Upload the 1.7.2 ISO.
2. Select **Create VM** and give it a name. Under **OS**, choose the uploaded ISO as the CD/DVD and select Linux.
3. Start with these settings, based on the virtual hardware used to test the 1.5 installer.

   | Setting | Value |
   | --- | --- |
   | Machine / BIOS | q35 / SeaBIOS |
   | Display | VirtIO-GPU |
   | Disk | New 16 GB or larger VirtIO Block disk |
   | CPU | 2 cores |
   | Memory | 3072 MB |
   | Network | VirtIO attached to your usual LAN bridge for online features |

4. Set **Options → Boot Order** to enable the CD/DVD first and the virtual disk second. Start the VM. Open **Console** and click inside it to send keys to the guest.
5. Choose **Install** and select the new blank virtual disk. Do not attach or select a physical host disk. Follow the confirmation instructions below.
6. At the first restart, use **Hardware → CD/DVD Drive → Edit → Do not use any media**. Put the virtual disk first in **Options → Boot Order** and boot the VM. If the installer menu appears again, eject the ISO before restarting.

[Proxmox VE virtual machine documentation](https://pve.proxmox.com/pve-docs/chapter-qm.html)

## Confirm the target disk

**Installation can erase the selected disk and replace its bootloader.** Check the disk name, capacity and model. Focus starts on **Cancel** every time.

| Key | Result |
| --- | --- |
| Right or Down | Highlight **Install** in red |
| Left or Up | Highlight **Cancel** in cyan |
| Tab | Switch between the two choices |
| Enter or OK | Confirm the highlighted choice |
| Esc or Back | Return to the disk list |
| Y | Return focus to **Cancel** without writing anything |

Only press Enter or OK on **Install** if the target is correct. Keep the system powered until installation finishes. Remove the USB or eject the virtual ISO on restart. The system should open Home.

OTA rollback cannot undo a disk installation. This ISO does not bundle Widevine, which some protected streams require.

## Remote access after installation

SSH starts disabled. Open **Settings → System → Remote Access** on the TV, set a personal password, then choose **Enable SSH**. An OTA update keeps your existing password. The default hostname is `herbos`, and the login user is `herbos`.
