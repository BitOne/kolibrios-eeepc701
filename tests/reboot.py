"""usage: reboot.py <usb key image with probe.ini> <key file> normal|direct <resets>
Restarts a virtual KolibriOS through the probe and counts the chipset resets.
The BIOS of QEMU makes one itself, so 1 means the BIOS only and 2 means that the kernel or the probe made one too.
Needs a QEMU with user networking."""
import importlib.util, os, subprocess, sys, time

disk, keyfile, way, want = sys.argv[1:5]
spec = importlib.util.spec_from_file_location("kprobe", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "probe.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
key = dict(l.strip().split("=", 1) for l in open(keyfile) if "=" in l)["key"].encode()
trace = disk + ".trace"
vm = subprocess.Popen(["qemu-system-x86_64", "-M", "pc,accel=kvm", "-cpu", "host", "-m", "256", "-display", "none", "-snapshot",
    "-device", "usb-ehci,id=e", "-drive", f"file={disk},if=none,id=u,format=raw", "-device", "usb-storage,bus=e.0,drive=u,bootindex=0",
    "-netdev", "user,id=n,hostfwd=tcp:127.0.0.1:7012-:7012", "-device", "e1000,netdev=n",
    "-trace", "cpu_out", "-trace", "memory_region_ops_write", "-D", trace], stderr=subprocess.DEVNULL)


def connect(t):
    """Return a probe connection, or None after t seconds."""
    end = time.time() + t
    while time.time() < end:
        try:
            return m.Probe("127.0.0.1", key)
        except (OSError, SystemExit):
            time.sleep(1)
    return None


def resets():
    """Return the writes to the chipset reset register seen so far."""
    return [l.strip() for l in open(trace, errors="replace") if "0xcf9 value 0x6 " in l]


k = connect(30)
before = len(resets()) if k else 0
said = ""
if k and way == "direct":
    k.s.settimeout(3)
    try:
        k.call("B", 100)
    except OSError:
        said = "connection closed"
elif k:
    said = k.reboot()
sent = time.time()
k2 = connect(35) if k else None
used = resets()[before:]
up = k2.info()[0]["uptime_s"] if k2 else -1
ok = bool(k2) and up < 30 and len(used) == int(want)
print("PASS" if ok else "FAIL", f"reboot {way}: {said}, back after {time.time() - sent:.0f} s, uptime {up} s, chipset resets {len(used)}, wanted {want}")
vm.kill()
os.unlink(trace)
sys.exit(not ok)
