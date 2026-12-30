#!/bin/bash
# usage: sudo eeepc701/make_usb.sh /dev/sdX
# Writes dist/kolibri.img, and probe.ini if there is one. Needs mtools, syslinux and dosfstools.
# Erases a USB key and makes it start KolibriOS. A disk image also works, for tests.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin LC_ALL=C MTOOLS_SKIP_CHECK=1
root=$(cd "$(dirname "$0")/.." && pwd); boot=$root/dist/usb; disk=${1:-}
if [ ! -d "$boot" ]; then
	boot=$(mktemp -d); trap 'rm -rf "$boot"' EXIT
	for tool in mcopy syslinux; do ln -s "$(command -v $tool || echo "/missing/$tool")" "$boot/$tool"; done
	for file in memdisk mbr.bin; do
		ln -s "$(find /usr/lib/syslinux /usr/share/syslinux -name $file 2>/dev/null | head -n 1)" "$boot/$file" || true
	done
	own=$boot
fi
stop() { echo "STOP: $*. Nothing was changed." >&2; exit 1; }

for file in mcopy syslinux memdisk mbr.bin; do
	[ -e "$boot/$file" ] || stop "$file is missing, install mtools and syslinux"
done
[ -f "$root/dist/kolibri.img" ] || stop "dist/kolibri.img is missing, run eeepc701/build.sh first"

if [ -b "$disk" ]; then
	[ "$(id -u)" = 0 ] || stop "run this with sudo"
	[ "$(lsblk -dnro TYPE "$disk")" = disk ] || stop "give the whole key, like /dev/sda, not a partition"
	[ "$(lsblk -dnro TRAN "$disk")" = usb ] || stop "$disk is not a USB disk"
	size=$(lsblk -bdnro SIZE "$disk")
	[ "$size" -ge 64000000 ] || stop "the key is too small"
	[ "$size" -lt 70000000000 ] || stop "$disk is larger than 64 GB, is it the right one"
	lsblk -o NAME,SIZE,MODEL,FSTYPE,FSUSED,LABEL,MOUNTPOINTS "$disk"
	read -rp "ALL files on this key will be erased. Type erase to go on: " answer
	[ "$answer" = erase ] || stop "not confirmed"
	for dev in $(lsblk -nrpo NAME,MOUNTPOINTS "$disk" | awk 'NF > 1 { print $1 }'); do
		umount "$dev" || stop "the key is in use, close its windows"
	done
elif [ -f "$disk" ]; then
	size=$(stat -c %s "$disk")
else
	stop "usage: sudo eeepc701/make_usb.sh /dev/sdX"
fi

work=$(mktemp -d); trap 'rm -rf "$work" ${own:+"$own"}' EXIT
key=$work/key.img; part=$key@@1M
truncate -s "$size" "$key"
printf 'label: dos\nstart=2048, type=c, bootable\n' | sfdisk --quiet "$key"
mkfs.vfat -F 32 -n KOLIBRI -h 2048 -g 255/63 --offset 2048 "$key" $(((size - 1048576) / 1024)) > /dev/null
printf 'DEFAULT kolibri\nLABEL kolibri\n KERNEL memdisk\n INITRD kolibri.img\n APPEND floppy\n' > "$work/syslinux.cfg"
"$boot/mcopy" -i "$part" "$root/dist/kolibri.img" "$boot/memdisk" "$work/syslinux.cfg" ::/
[ ! -f "$root/probe.ini" ] || "$boot/mcopy" -i "$part" "$root/probe.ini" ::/
PATH=$boot:$PATH "$boot/syslinux" --install --offset 1048576 "$key"
dd if="$boot/mbr.bin" of="$key" bs=440 count=1 conv=notrunc status=none
"$boot/mcopy" -n -i "$part" ::/kolibri.img - | cmp - "$root/dist/kolibri.img"

used=$((size < 67108864 ? size : 67108864))
[ "$(du -B1 --apparent-size "$key" | cut -f1)" = "$size" ]
cmp <(tail -c +$((used + 1)) "$key" | head -c 268435456) <(head -c $((size - used < 268435456 ? size - used : 268435456)) /dev/zero)
echo "Writing, do not unplug the key..."
exec 9< "$disk"
flock -w 20 9 || stop "the key is in use"
dd if="$key" of="$disk" bs=1M count="$used" iflag=count_bytes conv=notrunc,fsync status=none
[ ! -b "$disk" ] || blockdev --flushbufs "$disk"
cmp -n "$used" "$key" "$disk" || { echo "The key does not hold what was written, do not use it." >&2; exit 1; }
flock -u 9; exec 9<&-
[ ! -b "$disk" ] || blockdev --rereadpt "$disk" 2>/dev/null || true
echo "Done. KolibriOS is on the key and was read back without errors."
echo "If a window with the key opens, eject it there, then unplug it."
