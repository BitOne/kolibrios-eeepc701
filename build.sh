#!/bin/bash
# usage: build.sh <kolibrios source tree> <official kolibri.img> [output folder]
# Builds the image of the kolibrios folder and adds the remote control program and the clock program to it.
# The result is kolibri.img in the output folder, by default dist.
# Needs the packages listed in kolibrios/Dockerfile.
set -euo pipefail
root=$(cd "$(dirname "$0")" && pwd)
[ -f "$root/kolibrios/build.sh" ] || { echo "run this first: git submodule update --init" >&2; exit 1; }
out=$(realpath -m "${3:-$root/dist}")
export MTOOLS_SKIP_CHECK=1
"$root/kolibrios/build.sh" "$1" "$2" "$out"

work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
make -s -C "$root/app" B="$work" 2> "$work/log" || { cat "$work/log"; exit 1; }
for app in PROBE CLOCK; do
	cp "$work/$app" "$out/$app"
	"$out/kpackl" "$out/$app" > /dev/null
	mcopy -o -i "$out/kolibri.img" "$out/$app" ::/NETWORK/$app
done
mtype -i "$out/kolibri.img" ::/SETTINGS/AUTORUN.DAT |
	awk '{ print } /^\/SYS\/NETWORK\/@ZEROCONF/ {
		print "/SYS/NETWORK/PROBE      \"\"   0\t# Remote control, only with a probe.ini on the disk\r"
		print "/SYS/NETWORK/CLOCK      \"\"   0\t# Set the clock (UTC) once the network works\r" }' > "$work/autorun"
grep -q '^/SYS/NETWORK/PROBE' "$work/autorun"
mcopy -o -i "$out/kolibri.img" "$work/autorun" ::/SETTINGS/AUTORUN.DAT
