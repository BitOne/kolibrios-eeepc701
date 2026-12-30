"""usage: probe_screen.py vm <usb key image> <name> [panel options]
       probe_screen.py read <key file> <expected size> <name>
"vm" starts KolibriOS next to a simulated 915GM panel, with its network on 127.0.0.1:7100.
"read" copies the screen through the probe. It needs a QEMU with user networking in the same network namespace."""
import importlib.util, os, subprocess, sys, time

if sys.argv[1] == "vm":
    from harness import *
    disk, name = sys.argv[2:4]
    opt = "".join("," + o for o in sys.argv[4:])
    work = f"{S}/run-screen-{name}"; os.makedirs(work, exist_ok=True)
    subprocess.check_call(["cp", "--sparse=always", disk, f"{work}/key.img"])
    time.sleep(2)
    vm = VM("kos", ["-m", "256", "-vga", "none", "-device", "VGA,addr=3,xres=640,yres=480,xmax=640,ymax=480,edid=on",
                    "-device", "i915gm-panel,addr=2" + opt, "-device", "usb-ehci,id=e", "-drive", f"file={work}/key.img,if=none,id=u,format=raw",
                    "-device", "usb-storage,bus=e.0,drive=u,bootindex=0",
                    "-netdev", "socket,id=n,connect=127.0.0.1:7100", "-device", "e1000,netdev=n"], False, work)
    time.sleep(50); vm.close(); sys.exit()

keyfile, want, name = sys.argv[2:5]
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
spec = importlib.util.spec_from_file_location("kprobe", root + "/tools/probe.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
key = dict(l.strip().split("=", 1) for l in open(keyfile) if "=" in l)["key"].encode()
net = subprocess.Popen(["qemu-system-x86_64", "-M", "none", "-display", "none", "-netdev", "user,id=u,hostfwd=tcp:127.0.0.1:7012-:7012",
    "-netdev", "socket,id=s,listen=127.0.0.1:7100", "-netdev", "hubport,hubid=0,id=a,netdev=u", "-netdev", "hubport,hubid=0,id=b,netdev=s"])
k, end = None, time.time() + 45
while not k and time.time() < end:
    try:
        k = m.Probe("127.0.0.1", key)
    except (OSError, SystemExit):
        time.sleep(1)
if k:
    time.sleep(5); t = time.time()
    size = "%dx%d" % k.shot(f"{os.path.dirname(keyfile)}/screen-{name}.png")
print("PASS" if k and size == want else "FAIL", f"probe screen {name}:", f"{size} in {time.time() - t:.1f} s" if k else "no connection", "wanted", want)
net.kill()
