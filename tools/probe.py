#!/usr/bin/env python3
"""Control and inspect KolibriOS on the Eee PC through the PROBE program.

usage: probe.py [--host ADDRESS] [--key FILE] command
  find                    look for the probe on the local network
  info                    wifi state, driver load, driver log
  ps                      running programs and their processor use
  lag [ms]                how long programs are kept waiting
  shot FILE.png           copy the screen
  click X Y | move X Y    use the mouse
  type TEXT | key CODE    send characters to the active window (WIFI and most programs)
  scan TEXT               the same as keyboard codes, for TINYPAD and other editors: US layout, no Shift
  run PATH [PARAMETER]    start a program
  kill PID                stop a program
  board                   read the debug board
  ls PATH | get PATH FILE | put FILE PATH
  update KOLIBRI.IMG      replace the image on the disk it starts from, and check it
  watch SECONDS           restart the machine if no request comes for so long: 60 to 3600, 0 to stop
  reboot                  restart, with a direct reset if the normal way takes over 15 seconds
"""
import argparse, concurrent.futures, hashlib, hmac, os, socket, struct, sys, time, zlib

PORT = 7012
HERE = os.path.dirname(os.path.abspath(__file__))
ROWS = {2: "1234567890-=", 16: "qwertyuiop[]", 30: "asdfghjkl;'`", 43: "\\zxcvbnm,./", 57: " ", 28: "\n", 15: "\t"}
STATES = {0: "running", 1: "suspended", 2: "suspended", 3: "ending", 4: "crashed", 5: "waiting"}


def mac(key, data):
    return hmac.new(key, data, hashlib.sha1).digest()


class Probe:
    def __init__(self, host, key, port=PORT):
        self.s = socket.create_connection((host, port), 10)
        self.s.settimeout(8)
        mine = os.urandom(16)
        self.s.sendall(b"KPROBE1\n" + mine)
        if self.read(8) != b"KPROBE1\n":
            raise SystemExit("this is not a probe")
        nonces = self.read(16) + mine
        self.s.sendall(mac(key, b"C" + nonces))
        try:
            answer = self.read(20)
        except (ConnectionError, socket.timeout):
            raise SystemExit("the probe did not accept the key")
        if not hmac.compare_digest(answer, mac(key, b"S" + nonces)):
            raise SystemExit("the other side does not know the key")
        self.session, self.seq = mac(key, b"K" + nonces), 0
        self.s.settimeout(60)

    def read(self, n):
        d = bytearray()
        while len(d) < n:
            r = self.s.recv(n - len(d))
            if not r:
                raise ConnectionError("the probe closed the connection")
            d += r
        return bytes(d)

    def call(self, c, a=0, b=0, data=b""):
        body = c.encode() + struct.pack("<II", a & 0xffffffff, b & 0xffffffff) + data
        self.s.sendall(struct.pack("<I", len(body)) + mac(self.session, struct.pack("<I", self.seq) + body) + body)
        self.seq += 1
        return self.read(struct.unpack("<I", self.read(4))[0])

    def file(self, c, a, b, data):
        r = self.call(c, a, b, data)
        if len(r) < 8:
            raise SystemExit("the probe refused the request")
        return struct.unpack("<ii", r[:8]) + (r[8:],)

    def info(self):
        r = self.call("I")
        up, screen, size = struct.unpack("<iIi", r[:12])
        st = r[12:12 + size]
        v = struct.unpack("<IiIIIIIIII", st[:40])
        text = lambda b: b.split(b"\0")[0].decode("latin1")
        load, irqs, causes, longest = struct.unpack("<IIII", st[120:136])
        return dict(uptime_s=up / 100, screen=f"{(screen >> 16) + 1}x{(screen & 0xffff) + 1}",
                    state=text(st[92:120]), ssid=text(st[56:92]), signal=v[1], channel=v[2], rate_mbit=v[3] / 2,
                    sent=v[4], failed=v[5], retries=v[6], received=v[7], interrupts=v[8], stack_left=v[9],
                    load_percent=load / 10, interrupts_per_s=irqs, causes=hex(causes),
                    longest_ms=longest / 1000, longest_in=text(st[136:148])), text(r[12 + size:])

    def ps(self):
        r, out = self.call("P"), []
        for i in range(0, len(r), 80):
            e = r[i:i + 80]
            out.append(dict(pid=struct.unpack("<I", e[30:34])[0], name=e[10:21].split(b"\0")[0].decode("latin1").strip(),
                            cpu=struct.unpack("<I", e[:4])[0], state=STATES.get(e[50], str(e[50])),
                            memory=struct.unpack("<I", e[26:30])[0] + 1, window=struct.unpack("<iiii", e[34:50])))
        return out

    def lag(self, ms):
        return dict(zip(("longest_us", "waiting_ms", "gaps_under_5ms", "gaps_5_20ms", "gaps_20_100ms", "gaps_over_100ms"),
                        struct.unpack("<6I", self.call("G", ms))))

    def shot(self, path):
        w, h = map(int, self.info()[0]["screen"].split("x"))
        rows, step = [], 65536 // (w * 3)
        for y in range(0, h, step):
            n = min(step, h - y)
            d = self.call("S", y, w << 16 | n)
            for i in range(n):
                line = bytearray(d[i * w * 3:(i + 1) * w * 3])
                line[0::3], line[2::3] = line[2::3], line[0::3]
                rows.append(b"\0" + line)
        chunk = lambda t, b: struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b))
        with open(path, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
                    chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))
        return w, h

    def click(self, x, y):
        for b in (0, 1, 0):
            self.call("M", x << 16 | y, b)
            time.sleep(0.15)

    def key(self, code):
        return struct.unpack("<i", self.call("K", 2, code))[0]

    def scan(self, text):
        """Type as a US keyboard would, for programs that read keyboard codes."""
        codes = {c: first + i for first, row in ROWS.items() for i, c in enumerate(row)}
        if set(text) - set(codes):
            raise SystemExit("these characters need Shift: " + "".join(sorted(set(text) - set(codes))))
        for c in text:
            self.key(codes[c])
            self.key(codes[c] | 128)
            time.sleep(0.04)

    def ls(self, path):
        err, n, d = self.file("L", 0, 200, path.encode() + b"\0")
        if err and err != 6:
            raise SystemExit(f"cannot read {path}: error {err}")
        out = []
        for i in range(struct.unpack("<I", d[4:8])[0]):
            e = d[32 + i * 304:]
            out.append((e[40:304].split(b"\0")[0].decode("latin1"), bool(e[0] & 16), struct.unpack("<I", e[32:36])[0]))
        return out

    def get(self, path):
        out = b""
        while True:
            err, n, d = self.file("F", len(out), 65536, path.encode() + b"\0")
            if err and err != 6:
                raise SystemExit(f"cannot read {path}: error {err}")
            out += d
            if err == 6 or len(d) < 65536:
                return out

    def put(self, path, data):
        for i in range(0, max(len(data), 1), 32768):
            err, n, _ = self.file("W", i, 0, path.encode() + b"\0" + data[i:i + 32768])
            if err:
                raise SystemExit(f"cannot write {path}: error {err}")
        if self.get(path) != data:
            raise SystemExit(f"{path} was not written correctly")

    def rename(self, path, name):
        return self.file("N", 0, 0, path.encode() + b"\0" + name.encode() + b"\0")[0]

    def delete(self, path):
        return self.file("T", 0, 0, path.encode() + b"\0")[0]

    def run(self, path, param=""):
        return self.file("R", 0, 0, path.encode() + b"\0" + param.encode() + b"\0")[0]

    def home(self):
        """Find the folder that holds kolibri.img, and probe.ini to be sure."""
        for disk, is_dir, _ in self.ls("/"):
            if disk.rstrip("0123456789") not in ("usbhd", "hd", "sd"):
                continue
            for part, _, _ in self.ls("/" + disk):
                for sub in ("", "/kolibri", "/kolibrios"):
                    try:
                        names = {n.lower() for n, _, _ in self.ls(f"/{disk}/{part}{sub}")}
                    except SystemExit:
                        continue
                    if {"kolibri.img", "probe.ini"} <= names:
                        return f"/{disk}/{part}{sub}"
        raise SystemExit("kolibri.img was not found on a disk")

    def update(self, data):
        """Write the new image under another name, check it, then swap the names. The old one stays as kolibri.old."""
        if len(data) != 1474560 or data[510:512] != b"\x55\xaa":
            raise SystemExit("this is not a kolibri.img")
        home = self.home()
        self.put(home + "/kolibri.new", data)
        self.delete(home + "/kolibri.old")
        if self.rename(home + "/kolibri.img", "kolibri.old"):
            raise SystemExit("the old image could not be renamed, nothing changed")
        if self.rename(home + "/kolibri.new", "kolibri.img"):
            self.rename(home + "/kolibri.old", "kolibri.img")
            raise SystemExit("the new image could not be renamed, the old one is back")
        if self.get(home + "/kolibri.img") != data:
            raise SystemExit("the image on the disk is damaged, do not restart, run update again")
        return home

    def watch(self, seconds):
        """Arm the watchdog, or stop it with 0. A restart also stops it. Returns the time in use."""
        r = self.call("A", seconds)
        if len(r) != 4:
            raise SystemExit("this probe has no watchdog")
        return struct.unpack("<i", r)[0]

    def reboot(self):
        """Restart. The probe is stopped first, so a stuck restart can only be reset while the probe still answers."""
        time.sleep(2)
        try:
            self.s.settimeout(3)
            self.call("B", 3)
            end = time.time() + 15
            while time.time() < end:
                self.call("B", 0)
                time.sleep(1)
            self.call("B", 100)
        except OSError:
            return "restarting"
        return "direct reset sent"


def is_probe(host):
    try:
        with socket.create_connection((host, PORT), 1.5) as s:
            s.settimeout(5)
            s.sendall(b"KPROBE1\n" + os.urandom(16))
            d = b""
            while len(d) < 24 and (r := s.recv(24 - len(d))):
                d += r
            return host if d[:8] == b"KPROBE1\n" else None
    except OSError:
        return None


def find():
    """Try the probe port on the 254 addresses around this computer, only on a private network."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("192.0.2.1", 9))
        me = s.getsockname()[0]
    if not me.startswith(("192.168.", "10.", "172.")):
        raise SystemExit("not on a private network, use --host")
    base = me.rsplit(".", 1)[0]
    with concurrent.futures.ThreadPoolExecutor(64) as pool:
        return [h for h in pool.map(is_probe, (f"{base}.{i}" for i in range(1, 255)) ) if h]


def main():
    p = argparse.ArgumentParser(usage=__doc__)
    p.add_argument("--host")
    p.add_argument("--port", type=int, default=PORT)
    p.add_argument("--key", default=os.path.join(HERE, "..", "probe.ini"))
    p.add_argument("command")
    p.add_argument("args", nargs="*")
    o = p.parse_args()
    if o.command == "find":
        print("\n".join(find()) or "no probe found")
        return
    key = dict(l.strip().split("=", 1) for l in open(o.key) if "=" in l)["key"].encode()
    host = o.host or next(iter(find()), None)
    if not host:
        raise SystemExit("no probe found")
    k, a = Probe(host, key, o.port), o.args
    if o.command == "info":
        st, log = k.info()
        print("\n".join(f"{n}: {v}" for n, v in st.items()) + "\n\n" + log)
    elif o.command == "ps":
        for e in sorted(k.ps(), key=lambda e: -e["cpu"]):
            print(f"{e['pid']:6} {e['name']:12} {e['cpu']:12} {e['state']:10} {e['memory']:10} {e['window']}")
    elif o.command == "lag":
        print(k.lag(int(a[0]) if a else 5000))
    elif o.command == "shot":
        print("%dx%d" % k.shot(a[0]))
    elif o.command in ("click", "move"):
        x, y = int(a[0]), int(a[1])
        k.click(x, y) if o.command == "click" else k.call("M", x << 16 | y, 0)
    elif o.command == "type":
        for c in a[0]:
            k.key(ord(c))
            time.sleep(0.03)
    elif o.command == "scan":
        k.scan(a[0])
    elif o.command == "key":
        print(k.key(int(a[0], 0)))
    elif o.command == "run":
        print("result", k.run(*a[:2]))
    elif o.command == "kill":
        print("result", struct.unpack("<i", k.call("X", int(a[0])))[0])
    elif o.command == "board":
        print(k.call("D").decode("latin1"))
    elif o.command == "ls":
        for n, d, size in k.ls(a[0]):
            print(f"{size:10} {n}{'/' if d else ''}")
    elif o.command == "get":
        d = k.get(a[0])
        open(a[1], "wb").write(d)
        print(len(d), "bytes")
    elif o.command == "put":
        k.put(a[1], open(a[0], "rb").read())
        print("written and checked")
    elif o.command == "update":
        print("new image in", k.update(open(a[0], "rb").read()), ": it is used after a restart")
    elif o.command == "watch":
        n = k.watch(int(a[0]))
        print(f"restart after {n} seconds without a request" if n else "watchdog stopped")
    elif o.command == "reboot":
        print(k.reboot())
    else:
        raise SystemExit("unknown command, see --help")


if __name__ == "__main__":
    main()
