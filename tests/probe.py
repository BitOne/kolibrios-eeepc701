"""usage: probe.py <usb key image with probe.ini> <key file> <new kolibri.img>
Controls a virtual KolibriOS through the probe. Needs a QEMU with user networking."""
import importlib.util, os, socket, subprocess, sys, time

disk, keyfile, new = sys.argv[1:4]
work = os.path.dirname(disk)
spec = importlib.util.spec_from_file_location("kprobe", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "probe.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
key = dict(l.strip().split("=", 1) for l in open(keyfile) if "=" in l)["key"].encode()
bad = 0


def check(what, ok, info=""):
    global bad
    bad += not ok
    print("PASS" if ok else "FAIL", "probe:", what, info, flush=True)


start = time.time()
vm = subprocess.Popen(["qemu-system-x86_64", "-M", "pc,accel=kvm", "-cpu", "host", "-m", "256", "-display", "none",
    "-device", "usb-ehci,id=e", "-drive", f"file={disk},if=none,id=u,format=raw", "-device", "usb-storage,bus=e.0,drive=u,bootindex=0",
    "-netdev", "user,id=n,hostfwd=tcp:127.0.0.1:7012-:7012", "-device", "e1000,netdev=n",
    "-object", f"filter-dump,id=f,netdev=n,file={work}/probe.pcap"], stderr=subprocess.DEVNULL)


def connect(t=60):
    end = time.time() + t
    while time.time() < end:
        try:
            return m.Probe("127.0.0.1", key)
        except (OSError, SystemExit):
            time.sleep(1)
    print("FAIL probe: no connection"); vm.kill(); sys.exit(1)


k = connect()
st, log = k.info()
check("connected", True, f"after {time.time() - start:.0f} s, screen {st['screen']}")
names = [e["name"].upper() for e in k.ps()]
check("lists programs", any("PROBE" in n for n in names) and len(names) > 5, " ".join(names))
check("measures waiting", 0 < k.lag(1000)["longest_us"] < 100000)
home = k.home()
check("finds its disk", home.startswith("/usbhd"), home)
w, h = k.shot(work + "/probe1.png")
check("copies the screen", os.path.getsize(work + "/probe1.png") > 5000, f"{w}x{h}")
check("starts a program", k.run("/sys/tinypad") > 0)
time.sleep(3)
k.scan("hello from probe 42")
time.sleep(1)
k.shot(work + "/probe2.png")
pid = [e["pid"] for e in k.ps() if e["name"].upper().startswith("TINYPAD")]
check("stops a program", bool(pid) and not k.call("X", pid[0])[0] and not any(e["pid"] == pid[0] for e in k.ps()))
time.sleep(1)
k.click(33, 230); time.sleep(3)
k.shot(work + "/probe3.png")
check("clicks", any(e["name"].upper() == "WIFI" for e in k.ps()))
data = os.urandom(200001)
k.put(home + "/t.bin", data); check("writes and reads files", k.get(home + "/t.bin") == data); k.delete(home + "/t.bin")
check("deletes files", all(n.lower() != "t.bin" for n, _, _ in k.ls(home)))
k.s.close()
try:
    m.Probe("127.0.0.1", b"x" * 40); check("refuses a wrong key", False)
except SystemExit as e:
    check("refuses a wrong key", True, str(e))
s = socket.create_connection(("127.0.0.1", 7012)); s.sendall(b"KPROBE1\n" + os.urandom(16)); s.recv(24); s.sendall(os.urandom(20)); s.close()
k = connect(20)
k.session = b"y" * 20
try:
    k.call("I"); check("refuses a forged request", False)
except (ConnectionError, OSError):
    check("refuses a forged request", True)
k = connect(20)
img = open(new, "rb").read()
check("replaces the image", k.update(img) == home)
try:
    k.call("B", 3)
except (ConnectionError, OSError):
    pass
k.s.close(); time.sleep(5)
k = connect(80)
check("works after a restart", k.get(home + "/kolibri.img") == img and k.info()[0]["uptime_s"] < 80)
vm.kill()
sys.exit(bool(bad))
