"""Yaesu FT-847 CAT: protokół (5-bajtowe komendy binarne) i kontroler w tle.

Komendy: [P1 P2 P3 P4 OPCODE]. Częstotliwość w BCD, rozdzielczość 10 Hz.
Port: 8 bitów, brak parzystości, 2 bity stopu (4800 / 9600 / 57600 bd).
"""
import logging
import threading
import time

from i18n import tr

MODES = {
    0x00: "LSB", 0x01: "USB", 0x02: "CW", 0x03: "CWR", 0x04: "AM", 0x08: "FM",
    0x82: "CW-N", 0x83: "CWR-N", 0x84: "AM-N", 0x88: "FM-N",
}
MODE_TO_CODE = {v: k for k, v in MODES.items()}

OP_CAT_ON, OP_CAT_OFF = 0x00, 0x80
OP_PTT_ON, OP_PTT_OFF = 0x08, 0x88
OP_SAT_ON, OP_SAT_OFF = 0x4E, 0x8E
OP_SET_FREQ = {"main": 0x01, "sat_rx": 0x11, "sat_tx": 0x21}
OP_SET_MODE = {"main": 0x07, "sat_rx": 0x17, "sat_tx": 0x27}
OP_READ = {"main": 0x03, "sat_rx": 0x13, "sat_tx": 0x23}
OP_RX_STATUS, OP_TX_STATUS = 0xE7, 0xF7
OP_RPT_SHIFT, OP_RPT_OFFSET = 0x09, 0xF9          # P1: 0x09 minus, 0x49 plus, 0x89 simpleks
OP_CTCSS_MODE, OP_CTCSS_FREQ = 0x0A, 0x0B         # P1 trybu: 0x4A koder CTCSS, 0x8A wyłączony
RPT_MINUS, RPT_PLUS, RPT_SIMPLEX = 0x09, 0x49, 0x89
CTCSS_ENC_ON, CTCSS_OFF = 0x4A, 0x8A
TUNE_SECONDS = 5.0  # czas nośnej AM do strojenia tunera

# Tony CTCSS (Hz) i ich kody CAT w FT-847 (wg tabeli z Hamlib, ft847.c)
CTCSS_TONES = [67.0, 69.3, 71.9, 74.4, 77.0, 79.7, 82.5, 85.4, 88.5, 91.5, 94.8, 97.4, 100.0, 103.5,
               107.2, 110.9, 114.8, 118.8, 123.0, 127.3, 131.8, 136.5, 141.3, 146.2, 151.4, 156.7,
               162.2, 167.9, 173.8, 179.9, 186.2, 192.8, 203.5, 210.7, 218.1, 225.7, 233.6, 241.8, 250.3]
CTCSS_CODES = [0x3F, 0x39, 0x1F, 0x3E, 0x0F, 0x3D, 0x1E, 0x3C, 0x0E, 0x3B, 0x1D, 0x3A, 0x0D, 0x1C,
               0x0C, 0x1B, 0x0B, 0x1A, 0x0A, 0x19, 0x09, 0x18, 0x08, 0x17, 0x07, 0x16,
               0x06, 0x15, 0x05, 0x14, 0x04, 0x13, 0x03, 0x12, 0x02, 0x11, 0x01, 0x10, 0x00]


def ctcss_code(tone):
    """Najbliższy ton z tabeli FT-847 (tolerancja 0.5 Hz) albo None."""
    best = min(range(len(CTCSS_TONES)), key=lambda i: abs(CTCSS_TONES[i] - tone))
    return CTCSS_CODES[best] if abs(CTCSS_TONES[best] - tone) <= 0.5 else None


def freq_to_bcd(hz):
    s = f"{int(round(hz / 10)):08d}"
    return bytes(int(s[i:i + 2], 16) for i in range(0, 8, 2))


def bcd_to_freq(b):
    return int("".join(f"{x:02x}" for x in b[:4])) * 10


def smeter_text(raw):
    """Przybliżenie wg kalibracji Hamlib: raw 0..31 -> -54..+60 dB względem S9."""
    db = -54 + raw * 114 / 31
    if db <= 0:
        return f"S{max(0, round(9 + db / 6))}"
    return f"S9+{round(db)}"


class FT847Link:
    def __init__(self, port, gap=0.05):
        self.port = port
        self.gap = gap

    def cmd(self, op, params=(0, 0, 0, 0), reply=0):
        transact = getattr(self.port, "transact", None)
        if transact:  # OmniRig: sam kolejkuje komendy i pilnuje odstępów
            return transact(bytes(list(params) + [op]), reply)
        self.port.reset_input_buffer()
        self.port.write(bytes(list(params) + [op]))
        data = self.port.read(reply) if reply else b""
        time.sleep(self.gap)
        if reply and len(data) != reply:
            raise TimeoutError(tr("brak odpowiedzi radia"))
        return data


class RadioController:
    """Wątek, który odpytuje radio i wykonuje polecenia z GUI / rigctl."""

    def __init__(self, cfg, on_state):
        self.cfg = cfg
        self.on_state = on_state
        self.state = dict(connected=False, freq=0, mode="", smeter=0, squelch_open=False,
                          ptt=False, po=0, tune=False, error="")
        self._lock = threading.Lock()
        self._pending_freq = None
        self._actions = []
        self._stop = threading.Event()
        self._thread = None
        self._ptt_since = None  # start nadawania z programu (dla TOT); PTT z mikrofonu nie podlega TOT
        self._ptt_cmd_time = 0.0
        self._tune_req = None   # True = zacznij strojenie, False = przerwij
        self._tune_mode = None  # kod modu do przywrócenia; ustawiony = strojenie trwa
        self._tune_start = 0.0

    # --- API (dowolny wątek) ---
    def start(self):
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="ft847")
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def set_freq(self, hz):
        hz = int(round(hz / 10)) * 10
        if hz <= 0:
            return
        with self._lock:
            self._pending_freq = hz
        self._update(freq=hz)

    def set_mode(self, mode):
        if mode in MODE_TO_CODE:
            self._queue(lambda l: l.cmd(OP_SET_MODE["main"], (MODE_TO_CODE[mode], 0, 0, 0)))
            self._update(mode=mode)

    def set_repeater(self, offset_hz, ctcss_hz):
        """offset_hz: <0 minus, >0 plus, 0 simpleks; ctcss_hz: ton kodera albo 0/None = wyłączony."""
        def run(link):
            if offset_hz:
                link.cmd(OP_RPT_OFFSET, freq_to_bcd(abs(offset_hz)))
                link.cmd(OP_RPT_SHIFT, (RPT_PLUS if offset_hz > 0 else RPT_MINUS, 0, 0, 0))
            else:
                link.cmd(OP_RPT_SHIFT, (RPT_SIMPLEX, 0, 0, 0))
            code = ctcss_code(ctcss_hz) if ctcss_hz else None
            if code is not None:
                link.cmd(OP_CTCSS_FREQ, (code, 0, 0, 0))
                link.cmd(OP_CTCSS_MODE, (CTCSS_ENC_ON, 0, 0, 0))
            else:
                link.cmd(OP_CTCSS_MODE, (CTCSS_OFF, 0, 0, 0))
        self._queue(run)

    def set_ptt(self, on):
        if not self.state["connected"]:
            return
        self._queue(lambda l: l.cmd(OP_PTT_ON if on else OP_PTT_OFF))
        self._ptt_since = time.monotonic() if on else None
        self._ptt_cmd_time = time.monotonic()
        self._update(ptt=bool(on))

    def set_tune(self, on):
        """Nośna AM przez TUNE_SECONDS, potem powrót do poprzedniego modu."""
        with self._lock:
            if self.state["connected"]:
                self._tune_req = bool(on)

    def snapshot(self):
        with self._lock:
            return dict(self.state)

    # --- wewnętrzne ---
    def _queue(self, fn):
        with self._lock:
            self._actions.append(fn)

    def _update(self, **kw):
        if kw.get("error") and kw["error"] != self.state["error"]:
            logging.warning("Radio: %s", kw["error"])
        with self._lock:
            changed = any(self.state.get(k) != v for k, v in kw.items())
            self.state.update(kw)
            snap = dict(self.state)
        if changed:
            self.on_state(snap)

    def _open_port(self):
        if self.cfg["simulate"]:
            from sim import SimFT847
            return SimFT847()
        if self.cfg.get("cat_via") == "omnirig":
            from omnirig import OmniRigPort
            return OmniRigPort(int(self.cfg.get("omnirig_rig", 1)))
        import serial
        return serial.Serial(self.cfg["serial_port"], int(self.cfg["baud"]), bytesize=8,
                             parity="N", stopbits=2, timeout=0.3, write_timeout=1)

    def _run(self):
        while not self._stop.is_set():
            try:
                port = self._open_port()
            except Exception as e:
                self._update(connected=False, error=f"Port: {e}")
                self._stop.wait(3)
                continue
            link = FT847Link(port)
            shared = getattr(port, "shared", False)
            try:
                self._session(link)
            except Exception as e:
                self._update(connected=False, error=str(e))
            finally:
                try:
                    # przez OmniRig nie przerywamy nadawania, które zaczął inny program
                    if not shared or self._ptt_since or self._tune_mode is not None:
                        link.cmd(OP_PTT_OFF)
                        self._ptt_since = None
                    if self._tune_mode is not None:
                        self._tune_finish(link)
                    if not shared:
                        link.cmd(OP_CAT_OFF)
                except Exception:
                    pass
                port.close()
                self._update(connected=False, ptt=False, tune=False)
            self._stop.wait(2)

    def _tune_begin(self, link):
        if not link.cmd(OP_TX_STATUS, reply=1)[0] & 0x80:
            return  # radio już nadaje
        self._tune_mode = link.cmd(OP_READ["main"], reply=5)[4]
        self._tune_start = time.monotonic()
        link.cmd(OP_SET_MODE["main"], (MODE_TO_CODE["AM"], 0, 0, 0))
        # nie nadawaj, dopóki radio nie potwierdzi AM (inaczej poszłoby np. pełną mocą FM)
        if link.cmd(OP_READ["main"], reply=5)[4] != MODE_TO_CODE["AM"]:
            self._tune_finish(link)
            self._update(error=tr("Strojenie: radio nie przełączyło się na AM"))
            return
        link.cmd(OP_PTT_ON)
        self._tune_start = self._ptt_cmd_time = time.monotonic()
        self._update(tune=True, ptt=True, mode="AM", error="")

    def _tune_finish(self, link):
        """Wyłącza nośną, czeka na odbiór i przywraca mod sprzed strojenia."""
        link.cmd(OP_PTT_OFF)
        for _ in range(10):
            try:
                if link.cmd(OP_TX_STATUS, reply=1)[0] & 0x80:
                    break
            except TimeoutError:
                pass
        code = self._tune_mode
        link.cmd(OP_SET_MODE["main"], (code, 0, 0, 0))
        self._tune_mode = None
        self._ptt_cmd_time = 0.0
        self._update(tune=False, ptt=False, po=0, mode=MODES.get(code, f"0x{code:02X}"))

    def _session(self, link):
        shared = getattr(link.port, "shared", False)
        if not shared:
            link.cmd(OP_CAT_ON)
        if self._tune_mode is not None:  # połączenie padło w trakcie strojenia
            self._tune_finish(link)
        fails = 0
        period = self.cfg["poll_ms"] / 1000
        while not self._stop.is_set():
            t0 = time.monotonic()
            with self._lock:
                actions, self._actions = self._actions, []
                pf, self._pending_freq = self._pending_freq, None
                tune, self._tune_req = self._tune_req, None
            try:
                # każde inne polecenie (QSY, mod, PTT) najpierw kończy strojenie
                if self._tune_mode is not None and (pf is not None or actions or tune is False
                                                    or t0 - self._tune_start >= TUNE_SECONDS):
                    self._tune_finish(link)
                if pf is not None:
                    link.cmd(OP_SET_FREQ["main"], freq_to_bcd(pf))
                for fn in actions:
                    fn(link)
                if tune and self._tune_mode is None:
                    self._tune_begin(link)
                # zabezpieczenie: limit czasu nadawania
                if self._ptt_since and time.monotonic() - self._ptt_since > self.cfg["tx_timeout_s"]:
                    link.cmd(OP_PTT_OFF)
                    self._ptt_since = None
                    self._update(ptt=False, error=tr("TOT: nadawanie wyłączone po limicie czasu"))
                r = link.cmd(OP_READ["main"], reply=5)
                upd = dict(connected=True)
                with self._lock:
                    busy = self._pending_freq is not None
                if not busy:  # nie nadpisuj świeżo wpisanej częstotliwości
                    upd["freq"] = bcd_to_freq(r)
                upd["mode"] = MODES.get(r[4], f"0x{r[4]:02X}")
                # status nadawania czytamy zawsze, żeby wykryć też PTT z mikrofonu / pedału
                # (bit 7 = 0 oznacza nadawanie, bity 0-4 = moc wyjściowa)
                t = link.cmd(OP_TX_STATUS, reply=1)[0]
                tx = not (t & 0x80)
                if time.monotonic() - self._ptt_cmd_time < 0.4:
                    tx = self.state["ptt"]  # radio jeszcze nie przełączyło się po naszej komendzie
                if tx:
                    upd.update(ptt=True, po=t & 0x1F)
                else:
                    s = link.cmd(OP_RX_STATUS, reply=1)[0]
                    upd.update(ptt=False, smeter=s & 0x1F, squelch_open=not (s & 0x80), po=0)
                    self._ptt_since = None
                    if self._tune_mode is not None:
                        self._tune_finish(link)
                        upd["mode"] = self.state["mode"]
                        upd["error"] = tr("Strojenie: radio nie nadaje (poza pasmem?)")
                if fails:
                    upd["error"] = ""
                fails = 0
                self._update(**upd)
            except TimeoutError as e:
                fails += 1
                if shared and (err := link.port.status_error()):
                    with self._lock:  # bez łączności nic nie może czekać na później, zwłaszcza PTT
                        self._actions.clear()
                        self._pending_freq = self._tune_req = None
                    self._update(connected=False, error=err)
                    self._stop.wait(0.5)
                elif fails >= 5:
                    self._update(connected=False, error=str(e) if shared else tr("Brak odpowiedzi radia (CAT)"))
                    if not shared:
                        link.cmd(OP_CAT_ON)
            dt = time.monotonic() - t0
            wait = period - dt
            if self._tune_mode is not None:
                wait = min(wait, self._tune_start + TUNE_SECONDS - time.monotonic())
            self._stop.wait(max(0.0, wait))
