# KolibriOS on the Asus Eee PC 701

Everything to run KolibriOS on an Eee PC 701 with wifi, the screen at 800x480, and remote control.

The wifi driver, the Wifi window and the fixes for KolibriOS are not tied to this computer. They are in
[kolibrios-patches](https://github.com/BitOne/kolibrios-patches), which is a submodule here, in the folder `kolibrios`. This repository adds:

| File or folder | Role |
|---|---|
| `build.sh` | Builds the image: everything from `kolibrios`, plus the remote control program |
| `make_usb.sh` | Makes a USB key that starts it |
| `app` | The remote control program that runs on the Eee PC |
| `tools/probe.py` | The remote control client, for another computer |
| `tests` | Tests of the remote control, and of restart, packet loss and the screen through it |

## Status

Used on a real Eee PC 701 on 2026-12-30: wifi, 800x480, remote control and remote restart work.

After that the wifi driver was split into a common core and a card part, and the Wifi window moved to the System
panel. This version passes the tests in virtual machines. It has not run on the real machine yet.

## Build

Get this repository with its submodule, the KolibriOS sources at commit `07c49623`, and the official `kolibri.img` of
2026-12-22:

    git clone --recurse-submodules https://github.com/BitOne/kolibrios-eeepc701.git
    git clone https://git.kolibrios.org/KolibriOS/kolibrios.git kolibrios-src
    git -C kolibrios-src checkout 07c49623
    cd kolibrios-eeepc701
    ./build.sh ../kolibrios-src official-kolibri.img

`kolibrios/Dockerfile` lists the packages. The result is `dist/kolibri.img`.

## Install

1. In the BIOS, "Onboard WLAN" must be enabled. Wifi must also be on (Fn+F2), or the card
   disappears from the system.
2. Make a USB key: `sudo ./make_usb.sh /dev/sdX`. It erases the key. `lsblk` shows its name.
   If you already start KolibriOS from a disk, copy `dist/kolibri.img` over the old file there. Keep a copy of the old one.
3. Set the USB key as the first boot device in the BIOS, or a restart goes to the internal disk.

Then open System panel, Wifi, to choose your network. The
[wifi instructions](https://github.com/BitOne/kolibrios-patches#wifi) also explain the messages of that window.

The screen goes to 800x480 only if KolibriOS was started in a video mode with 32 or 16 bits per pixel. Choose one on
the blue screen.

## Remote control

`tools/probe.py` controls the Eee PC from another computer on the same network: screen copy, keys, mouse,
programs, files, driver state, and a new `kolibri.img` without moving the USB key. See `tools/probe.py --help`.

It works only if `probe.ini` is next to `kolibri.img` on the disk. Make it once, in the top folder of this project:

    (umask 077; printf '[probe]\r\nkey=%s\r\n' "$(openssl rand -hex 32)" > probe.ini)

That file holds a secret key. Whoever has it
controls the machine, so do not share it. `make_usb.sh` copies it to the key. Delete it from the disk to turn
the remote control off. Each request is signed with the key, but the traffic is not encrypted by the probe:
other computers on your network could read the screen copies and files that are sent.
KolibriOS shows a message when the probe starts.

The image has `/NETWORK/PROBE` and a line in `AUTORUN.DAT` for it.

## Tests

The tests need the setup described in [kolibrios-patches](https://github.com/BitOne/kolibrios-patches#tests), and a QEMU with user networking
for those that use the network of the host. Each test has its usage in its first lines.

## Licences

GPL version 2, see `LICENSE`.
