"""usage: tcp_loss.py <usb key image with probe.ini> <key file> <percent> [seconds]
Copies the screen through the probe while a relay loses network packets in both directions.
Reports the calls that worked, the longest wait and the calls that never got an answer."""
import importlib.util, os, random, socket, subprocess, sys, threading, time

disk, keyfile, percent = sys.argv[1], sys.argv[2], float(sys.argv[3])
seconds = float(sys.argv[4]) if len(sys.argv) > 4 else 30
spec = importlib.util.spec_from_file_location("kprobe", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "probe.py"))
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
key = dict(l.strip().split("=", 1) for l in open(keyfile) if "=" in l)["key"].encode()
loss, lost, passed = 0, 0, 0


def exact(s, n):
    d = b""
    while len(d) < n:
        r = s.recv(n - len(d))
        if not r:
            raise OSError("closed")
        d += r
    return d


def relay(a, b):
    """Pass Ethernet frames from a to b and lose some."""
    global lost, passed
    try:
        while True:
            head = exact(a, 4)
            frame = exact(a, int.from_bytes(head, "big"))
            if random.random() * 100 < loss:
                lost += 1
            else:
                passed += 1
                b.sendall(head + frame)
    except OSError:
        pass


gate = socket.create_server(("127.0.0.1", 7101))
net = subprocess.Popen(["qemu-system-x86_64", "-M", "none", "-display", "none", "-netdev", "user,id=u,hostfwd=tcp:127.0.0.1:7012-:7012",
    "-netdev", "socket,id=s,listen=127.0.0.1:7100", "-netdev", "hubport,hubid=0,id=a,netdev=u", "-netdev", "hubport,hubid=0,id=b,netdev=s"],
    stderr=subprocess.DEVNULL)
time.sleep(1)
vm = subprocess.Popen(["qemu-system-x86_64", "-M", "pc,accel=kvm", "-cpu", "host", "-m", "256", "-display", "none", "-snapshot",
    "-device", "usb-ehci,id=e", "-drive", f"file={disk},if=none,id=u,format=raw", "-device", "usb-storage,bus=e.0,drive=u,bootindex=0",
    "-netdev", "socket,id=n,connect=127.0.0.1:7101", "-device", "e1000,netdev=n"], stderr=subprocess.DEVNULL)
guest, _ = gate.accept()
host = socket.create_connection(("127.0.0.1", 7100))
for pair in ((guest, host), (host, guest)):
    threading.Thread(target=relay, args=pair, daemon=True).start()


def connect(t):
    end = time.time() + t
    while time.time() < end:
        try:
            return m.Probe("127.0.0.1", key)
        except (OSError, SystemExit):
            time.sleep(1)


k = connect(30)
good, stuck, longest, wrong = 0, 0, 0, 0
if k:
    time.sleep(3)
    want = k.call("S", 0, 200 << 16 | 27)
    loss, end = percent, time.time() + seconds
    while time.time() < end and k:
        k.s.settimeout(20)
        t = time.time()
        try:
            wrong += k.call("S", 0, 200 << 16 | 27) != want
            good += 1
            longest = max(longest, time.time() - t)
        except OSError:
            stuck += 1
            break
ok = bool(k) and good > 5 and not stuck and not wrong
print("PASS" if ok else "FAIL", f"tcp loss {percent:g}%: {good} answers, {wrong} wrong, longest wait {longest:.1f} s, stuck {stuck}, frames lost {lost} of {lost + passed}", flush=True)
vm.kill(); net.kill()
os._exit(not ok)
