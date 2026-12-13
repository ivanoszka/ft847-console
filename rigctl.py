"""Serwer zgodny z Hamlib rigctld (model „Hamlib NET rigctl”), żeby WSJT-X / loggery
mogły korzystać z radia razem z konsolą. Nasłuch tylko na 127.0.0.1."""
import socket
import threading

from cat import MODE_TO_CODE
from i18n import tr

# Ten sam zestaw co rigctld w trybie protokołu 0 (z gqrx) — WSJT-X go akceptuje.
DUMP_STATE = """0
2
2
150000.000000 1500000000.000000 0x1ff -1 -1 0x10000003 0x3
0 0 0 0 0 0 0
0 0 0 0 0 0 0
0x1ff 1
0x1ff 0
0 0
0x1e 2400
0x2 500
0x1 8000
0x1 2400
0x20 15000
0x20 8000
0x40 230000
0 0
9990
9990
10000
0
10
10 20 30
0x3effffff
0x3effffff
0x7fffffff
0x7fffffff
0x7fffffff
0x7fffffff
"""

TO_HAMLIB = {"CW-N": "CW", "CWR-N": "CWR", "AM-N": "AM", "FM-N": "FM"}
FROM_HAMLIB = {"PKTUSB": "USB", "PKTLSB": "LSB", "PKTFM": "FM", "PKTAM": "AM", "WFM": "FM"}
PASSBAND = {"USB": 2400, "LSB": 2400, "CW": 500, "CWR": 500, "AM": 6000, "FM": 12000}

LONG = {"\\get_freq": "f", "\\set_freq": "F", "\\get_mode": "m", "\\set_mode": "M",
        "\\get_ptt": "t", "\\set_ptt": "T", "\\get_vfo": "v", "\\set_vfo": "V",
        "\\get_split_vfo": "s", "\\set_split_vfo": "S", "\\get_split_freq": "i",
        "\\get_split_mode": "x", "\\get_level": "l"}


class RigctlServer:
    def __init__(self, ctrl, port, on_status):
        self.ctrl, self.port, self.on_status = ctrl, int(port), on_status
        self._sock = None
        self._clients = 0

    def start(self):
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._sock.bind(("127.0.0.1", self.port))
            self._sock.listen(5)
        except OSError as e:
            self.on_status(tr("rigctl: nie mogę otworzyć portu {port} ({e})", port=self.port, e=e))
            return
        threading.Thread(target=self._accept, daemon=True, name="rigctl").start()
        self._status()

    def stop(self):
        if self._sock:
            self._sock.close()
            self._sock = None

    def _status(self):
        self.on_status(tr("rigctl 127.0.0.1:{port} — klientów: {n}", port=self.port, n=self._clients))

    def _accept(self):
        while self._sock:
            try:
                c, _ = self._sock.accept()
            except OSError:
                return
            threading.Thread(target=self._client, args=(c,), daemon=True).start()

    def _client(self, c):
        self._clients += 1
        self._status()
        try:
            f = c.makefile("rwb", buffering=0)
            buf = b""
            while True:
                chunk = c.recv(1024)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    reply = self.handle(line.decode("ascii", "replace").strip())
                    if reply is None:
                        return
                    if reply:
                        f.write(reply.encode())
        except OSError:
            pass
        finally:
            c.close()
            self._clients -= 1
            self._status()

    def handle(self, line):
        if not line:
            return ""
        if line[0] in "+;|,":
            line = line[1:]
        t = line.split()
        cmd, args = LONG.get(t[0], t[0]), t[1:]
        st = self.ctrl.snapshot()
        mode = TO_HAMLIB.get(st["mode"], st["mode"]) or "USB"
        ok = "RPRT 0\n"
        if cmd in ("q", "Q"):
            return None
        if cmd == "\\dump_state":
            return DUMP_STATE
        if cmd == "\\chk_vfo":
            return "0\n"
        if cmd == "\\get_powerstat":
            return "1\n"
        if cmd in ("f", "i"):
            return f"{st['freq']}\n"
        if cmd == "F" and args:
            self.ctrl.set_freq(float(args[0]))
            return ok
        if cmd in ("m", "x"):
            return f"{mode}\n{PASSBAND.get(mode, 2400)}\n"
        if cmd == "M" and args:
            m = FROM_HAMLIB.get(args[0], args[0])
            if m not in MODE_TO_CODE:
                return "RPRT -1\n"
            self.ctrl.set_mode(m)
            return ok
        if cmd == "t":
            return f"{1 if st['ptt'] else 0}\n"
        if cmd == "T" and args:
            self.ctrl.set_ptt(args[0] != "0")
            return ok
        if cmd == "v":
            return "VFOA\n"
        if cmd == "V":
            return ok
        if cmd == "s":
            return "0\nVFOA\n"
        if cmd == "S":
            return ok if (args and args[0] == "0") else "RPRT -11\n"
        if cmd == "l" and args and args[0] == "STRENGTH":
            return f"{round(-54 + st['smeter'] * 114 / 31)}\n"
        return "RPRT -11\n"
