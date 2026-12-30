"""usage: probe_wifi.py <usb key image> yes|no
Tells if the probe answers over the simulated wifi. The key must hold wifi.ini, and probe.ini for "yes"."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kolibrios", "tests"))
from harness import *

disk, want = sys.argv[1:3]
work = f"{S}/run-pw-{want}"; os.makedirs(work, exist_ok=True)
subprocess.check_call(["cp", "--sparse=always", disk, f"{work}/key.img"])
a = ap(work, "wpa2")
k = kos(work, None, args=["-device", "usb-ehci,id=e", "-drive", f"file={work}/key.img,if=none,id=u,format=raw",
                          "-device", "usb-storage,bus=e.0,drive=u,bootindex=0"])
joined = bool(wait_log(k, work, "connected to", 45)); time.sleep(12)
out = a.sh("(printf 'KPROBE1\\n0123456789abcdef'; sleep 3) | nc -w 5 192.168.77.104 7012 | wc -c", 15)[1]
alive = ", 0% packet loss" in a.sh("ping -c 3 -W 1 192.168.77.104", 8)[1]
ok = joined and alive and (out.split()[-1:] == ["24"]) == (want == "yes")
print("PASS" if ok else "FAIL", f"probe over wifi: joined {joined}, alive {alive}, answer {out.strip()!r}, wanted {want}")
k.close(); a.close(); sys.exit(not ok)
