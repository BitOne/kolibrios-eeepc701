# KolibriOS on the Asus Eee PC 701

Wifi for KolibriOS, fixes for KolibriOS itself, and what is needed to run it all on an Eee PC 701.

| Folder | What it holds | For which machines |
|---|---|---|
| [`patches`](patches/README.md) | Fixes for the KolibriOS network code, restart, address requests and Intel screen driver | Any machine |
| [`driver`](driver/README.md) | Wifi driver core with WPA2, and the driver for Atheros AR5007EG cards | Core: any card. Driver: AR5007EG |
| `app` | The Wifi window, the remote control program, test programs | Any machine |
| `eeepc701` | Build of a ready image, and a USB key maker | Eee PC 701 |
| `tools` | Builders for each part, the remote control client, card models for QEMU | |
| `tests` | Tests in virtual machines | |

KolibriOS has no wifi support of its own. The driver contains the code to join networks and encrypt, and the
rest of the system sees a normal network card.

## Status

Used on a real Eee PC 701 on 2026-12-30: joins a WPA2 home network, screen at 800x480, driver load about 1%.
Joining a network stops all programs once for about 0.1 second.

After that the driver was split into a common core and a card part, and the Wifi window moved to the System panel.
This version passes the tests in virtual machines. It has not run on the real machine yet.

## Wifi

Open System panel, then Wifi. It is also in the menu, under Network. Choose your network, type the password, tick
"Remember on this disk" and click Connect.

The name and password are saved in `wifi.ini`, next to `kolibri.img`, and used at each start.
The password is plain text: anyone who has the disk can read it. Clear the box to delete the file.
Without the box, the settings are gone at power off. `kolibri.img` itself never gets the password.

The window looks for `kolibri.img` in the top folder, `/kolibri` or `/kolibrios` of USB disks first, then
internal disks. It does not write to other disks. The disk should be FAT32, the only type tested.
For a start without such a disk, `tools/set_wifi.py kolibri.img` puts the password inside the image.

### What works

- WPA2 with a password (AES), also on WPA/WPA2 mixed networks, and open networks.
- Hidden networks, channels 1 to 13, 2.4 GHz only, because the card has no 5 GHz radio.
- Reconnecting after the access point was away.

Not supported: WEP, WPA1 only, WPA3 only, 802.11n speeds, power saving, company logins (802.1X).

### If it does not work

Open the Wifi window and note the lines at the bottom.

| Message | Meaning |
|---|---|
| no wifi card found | Wifi is off in the BIOS or with Fn+F2, or the driver did not load |
| not found, N networks in range | Wrong name, 5 GHz only, or no reception if N is 0 |
| security does not match | The network needs WPA3, WEP or WPA1. Allow WPA2 on the router |
| the password is probably wrong | Check it with the Show button. The keyboard layout matters |

If KolibriOS does not start at all, go back to your old image.

The last line shows the load of the driver, the interrupts per second, their causes as a number,
and the longest time one step of the driver has used. It helps to find the cause when the system is slow.

The screen stays at 640x480 if KolibriOS was started in a VGA mode. On the blue screen, choose a
video mode with 32 or 16 bits per pixel. The screen driver changes nothing if it finds a state it does not know.

## Build

You need the KolibriOS sources, commit `07c49623`, and the official `kolibri.img` of 2026-12-22. Other versions may
work, but the patches may not apply.

    git clone https://git.kolibrios.org/KolibriOS/kolibrios.git
    git -C kolibrios checkout 07c49623
    eeepc701/build.sh kolibrios official-kolibri.img

`eeepc701/Dockerfile` lists the packages. The result is `dist/kolibri.img`. The boot screen shows a version that
ends in `-w` when the patched kernel runs.

## Install on the Eee PC 701

1. In the BIOS, "Onboard WLAN" must be enabled. Wifi must also be on (Fn+F2), or the card
   disappears from the system.
2. Make a USB key: `sudo eeepc701/make_usb.sh /dev/sdX`. It erases the key. `lsblk` shows its name.
   If you already start KolibriOS from a disk, copy `dist/kolibri.img` over the old file there. Keep a copy of the old one.
3. Set the USB key as the first boot device in the BIOS, or a restart goes to the internal disk.

## Remote control

`tools/probe.py` controls the Eee PC from another computer on the same network: screen copy, keys, mouse,
programs, files, driver state, and a new `kolibri.img` without moving the USB key. See `tools/probe.py --help`.

It works only if `probe.ini` is next to `kolibri.img` on the disk. Make it once, in the top folder of this project:

    (umask 077; printf '[probe]\r\nkey=%s\r\n' "$(openssl rand -hex 32)" > probe.ini)

That file holds a secret key. Whoever has it
controls the machine, so do not share it. `eeepc701/make_usb.sh` copies it to the key. Delete it from the disk to turn
the remote control off. Each request is signed with the key, but the traffic is not encrypted by the probe:
other computers on your network could read the screen copies and files that are sent.
KolibriOS shows a message when the probe starts.

## Changes to the official image

- Added: `/DRIVERS/ATH5K.SYS`, `/NETWORK/WIFI`, and `/SETTINGS/WIFIDRV.INI`, the list of known cards.
- Added: a Wifi entry in the System panel and in the Network menu, with a new icon in `ICONS32.PNG` and `ICONS18.PNG`.
- Added: a line in `AUTORUN.DAT` that starts `WIFI` with `auto`, to join the saved network.
- Added: `/NETWORK/PROBE` and its line in `AUTORUN.DAT`, see Remote control.
- `/NETWORK/NETCFG`: knows the cards of `driver/cards.ini`.
- `/KERNEL.MNT`, `/DRIVERS/VIDINTEL.SYS`, `/NETWORK/@ZEROCONF`: the fixes of [`patches`](patches/README.md).

## Tests

`tests/unit.sh` runs on any PC with gcc. It checks the encryption and the 802.11 code.

The other tests run KolibriOS in QEMU, next to a second virtual machine with a Linux access point. They need:

- QEMU 10.1 with `tools/qemu/ath5k_ar2425.c` and `i915gm_panel.c` added to `hw/net`. They are models of the
  wifi card and of the Intel screen chip.
- Linux 6.12 built with `tests/ap/linux.config` and `tests/ap/linux.patch`. The patch is for the tests only. It allows
  channels 12 and 13, and avoids a race when the ath5k driver of Linux finishes sending.
- hostapd and a static busybox, packed by `tests/ap/build.sh`.
- The images made by `tests/build.sh`.

`tests/harness.py` shows where these files must be. Each test has its usage in its first lines.

## Licences

GPL version 2, see `LICENSE`, like KolibriOS and Linux. The files in `driver/ath5k`, and `ath.h`, `reg.h` and `hw.c`, come from
Linux 6.12.60 and keep the licence written in each file, mostly ISC. They are unchanged, except `debug.h`,
which is a short replacement.
