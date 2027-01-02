> The code of this repository was written by AI under human supervision.

# KolibriOS on the Asus Eee PC 701

Everything to run KolibriOS on an Eee PC 701 with wifi, the screen at 800x480, a clock that is set from the network, and
a probe to control it from another computer.

The wifi driver, the Wifi window and the fixes for KolibriOS are not tied to this computer. They are in
[kolibrios-patches](https://github.com/BitOne/kolibrios-patches), which is a submodule here, in the folder `kolibrios`. This repository adds:

| File or folder | Role |
|---|---|
| `build.sh` | Builds the image: everything from `kolibrios`, plus the probe and the clock program |
| `make_usb.sh` | Makes a USB key that starts it |
| `app/probe.c` | The probe: the remote control program that runs on the Eee PC |
| `app/clock.c` | The clock program: sets the clock from a time server |
| `tools/probe.py` | The client of the probe, for another computer |
| `tests` | Tests of the probe, and of restart, packet loss and the screen through it |

## Status

Used on a real Eee PC 701 on 2026-12-30: wifi, 800x480, the Wifi window in the System panel, the probe and remote
restart work. Joining a network stops all programs once for about 0.1 second.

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

## The clock

Secure sites do not work when the date is wrong. `/NETWORK/CLOCK` starts with KolibriOS and sleeps until the kernel
sends the event that says the network address has changed. Then it asks `pool.ntp.org` for the time and sets the clock.
It tries again until it gets an answer.

The clock shows UTC. To show the time of your place, add a line to the `[system]` part of `/SETTINGS/SYSTEM.INI`. It has
the form of the `TZ` variable on Linux. This is the one for Paris, Berlin and Madrid:

    timezone=CET-1CEST,M3.5.0,M10.5.0/3

`TIMEZONE='CET-1CEST,M3.5.0,M10.5.0/3' ./build.sh ...` puts it in the image. In a zone with summer time `CLOCK` stays in
memory and changes the hour on the right day. Programs that need UTC, such as browsers, must read this line too.
NetSurf does this.

`tests/zone.c` compares the time zone code with the C library of Linux.

## The probe: remote control

The probe is a small program, `/NETWORK/PROBE`, that starts with KolibriOS and listens on TCP port 7012.
`tools/probe.py` talks to it from another computer on the same network. It needs only Python 3:

| Command | What it does |
|---|---|
| `tools/probe.py find` | Finds the Eee PC on the network |
| `tools/probe.py info` | Shows the wifi state, the driver load and the driver log |
| `tools/probe.py shot screen.png` | Copies the screen |
| `tools/probe.py click 100 200` | Clicks. `type`, `key` and `scan` send text and keys |
| `tools/probe.py ps` | Lists programs. `run` and `kill` start and stop them |
| `tools/probe.py lag` | Measures how long programs are kept waiting |
| `tools/probe.py get PATH FILE` | Reads a file. `put` writes one, `ls` lists a folder |
| `tools/probe.py update dist/kolibri.img` | Replaces the image on the disk, without moving the USB key |
| `tools/probe.py watch 600` | Restarts the Eee PC if no request comes for 600 seconds. `watch 0` stops it |
| `tools/probe.py reboot` | Restarts the Eee PC |

`tools/probe.py --help` has the full list.

The watchdog is for tests without a person next to the machine. It is off at each start. It works when the network code
of the kernel is stuck, because its thread makes no network calls. It resets the chipset at once, so unsaved work is
lost. It cannot help when the whole kernel is frozen.

It works only if `probe.ini` is next to `kolibri.img` on the disk. Make it once, in the top folder of this project:

    (umask 077; printf '[probe]\r\nkey=%s\r\n' "$(openssl rand -hex 32)" > probe.ini)

That file holds a secret. Whoever has it controls the machine, so do not share it. `make_usb.sh` copies it to
the USB key. Delete it from the disk to turn the probe off. Each request is signed with the secret, but the traffic is not encrypted by the probe:
other computers on your network could read the screen copies and files that are sent.
KolibriOS shows a message when the probe starts.

## Tests

The tests need the setup described in [kolibrios-patches](https://github.com/BitOne/kolibrios-patches#tests), and a QEMU with user networking
for those that use the network of the host. Each test has its usage in its first lines.

## Licences

GPL version 2, see `LICENSE`.
