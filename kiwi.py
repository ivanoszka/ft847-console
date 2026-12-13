"""Źródło waterfalla z KiwiSDR (WebSocket /W/F).

Każde źródło waterfalla ma ten sam interfejs (później dołączy RTL-SDR):
    start(), stop(), set_center(hz), set_zoom(z)
    on_row(dB: np.ndarray, start_hz: float, span_hz: float), on_status(str)
"""
import struct
import threading
import time

import numpy as np
import websocket

from i18n import tr

WF_BINS = 1024
MAX_ZOOM = 14
KIWI_MAX_HZ = 30_000_000


class Blocked(Exception):
    """Odbiornik odmawia na stałe — nie ma sensu ponawiać."""


class KiwiWaterfall:
    def __init__(self, host, port, password, zoom, on_row, on_status, tls=False):
        self.host, self.port, self.password, self.tls = host, int(port), password, tls
        self.on_row, self.on_status = on_row, on_status
        self.bandwidth = 30e6
        self._zoom = int(zoom)
        self._cf = None
        self._dirty = True
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="kiwi")
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=3)

    def set_center(self, hz):
        with self._lock:
            if hz != self._cf:
                self._cf, self._dirty = hz, True

    def set_zoom(self, z):
        with self._lock:
            self._zoom, self._dirty = int(z), True

    # --- wątek ---
    def _run(self):
        backoff = 2
        while not self._stop.is_set():
            try:
                self._session()
                backoff = 2
            except Blocked as e:
                self.on_status(f"KiwiSDR: {e}")
                return
            except Exception as e:
                self.on_status(tr("KiwiSDR: {e} — ponawiam za {s} s", e=e, s=backoff))
            self._stop.wait(backoff)
            backoff = min(backoff * 2, 60)

    def _session(self):
        url = f"{'wss' if self.tls else 'ws'}://{self.host}:{self.port}/kiwi/{int(time.time() * 1000)}/W/F"
        self.on_status(tr("KiwiSDR: łączę z {host}:{port}…", host=self.host, port=self.port))
        ws = websocket.create_connection(url, timeout=10)
        self._got_rows = False
        try:
            ws.settimeout(0.5)
            for m in (f"SET auth t=kiwi p={self.password}",
                      "SERVER DE CLIENT ft847console W/F",
                      "SET ident_user=FT847-Console",
                      "SET maxdb=0 mindb=-130", "SET wf_speed=4", "SET wf_comp=0"):
                ws.send(m)
            with self._lock:
                self._dirty = True
            last_ka = last_tune = 0.0
            out_of_range = False
            while not self._stop.is_set():
                now = time.monotonic()
                if now - last_ka >= 1:
                    ws.send("SET keepalive")
                    last_ka = now
                with self._lock:
                    dirty, cf, zoom = self._dirty, self._cf, self._zoom
                if dirty and cf is not None and now - last_tune > 0.1:
                    with self._lock:
                        self._dirty = False
                    if 0 < cf <= KIWI_MAX_HZ:
                        ws.send(f"SET zoom={zoom} cf={cf / 1000:.3f}")
                        if out_of_range:
                            self.on_status(tr("KiwiSDR: {host} — połączony", host=self.host))
                        out_of_range = False
                    elif not out_of_range:
                        self.on_status(tr("KiwiSDR: częstotliwość poza zakresem 0–30 MHz"))
                        out_of_range = True
                    last_tune = now
                try:
                    op, data = ws.recv_data()
                except websocket.WebSocketTimeoutException:
                    continue
                if op == websocket.ABNF.OPCODE_CLOSE:
                    raise ConnectionError(tr("serwer zamknął połączenie"))
                if data:
                    self._handle(data)
        finally:
            ws.close()

    def _handle(self, data):
        tag = data[:3]
        if tag == b"MSG":
            txt = data[4:].decode("utf-8", "replace")
            for tok in txt.split(" "):
                k, _, v = tok.partition("=")
                if k == "bandwidth":
                    self.bandwidth = float(v)
                elif k == "too_busy":
                    # v = liczba kanałów, które właściciel udostępnia programom (nie przeglądarce)
                    if v == "0":
                        raise Blocked(tr("{host} wpuszcza tylko przeglądarkę, nie programy — "
                                         "wybierz inny: Konsola → Odbiorniki SDR", host=self.host))
                    raise ConnectionError(tr("wszystkie kanały dla programów ({v}) zajęte", v=v))
                elif k == "badp" and v == "1":
                    raise Blocked(tr("odbiornik wymaga hasła albo jest pełny"))
                elif k == "badp" and v == "5":
                    raise ConnectionError(tr("odbiornik pozwala na jedno połączenie z Twojego IP "
                                             "(zamknij go w przeglądarce)"))
                elif k == "down":
                    raise ConnectionError(tr("odbiornik wyłączony"))
                elif k == "wf_setup":
                    self.on_status(tr("KiwiSDR: {host} — połączony", host=self.host))
        elif tag == b"W/F":
            body = data[4:]
            if len(body) < 12 + WF_BINS:
                return
            x_bin, flags, _seq = struct.unpack("<III", body[:12])
            zoom = flags & 0xFFFF
            db = np.frombuffer(body[12:12 + WF_BINS], dtype=np.uint8).astype(np.float32) - 255.0
            start = x_bin * self.bandwidth / (WF_BINS * 2 ** MAX_ZOOM)
            span = self.bandwidth / 2 ** zoom
            if not self._got_rows:
                self._got_rows = True
                self.on_status(tr("KiwiSDR: {host} — odbieram waterfall ({k} kHz)", host=self.host, k=f"{span / 1e3:.0f}"))
            self.on_row(db, start, span)


class SimWaterfall:
    """Sztuczny waterfall do testów bez internetu."""

    def __init__(self, zoom, on_row, on_status):
        self._zoom, self.on_row, self.on_status = zoom, on_row, on_status
        self._cf = 14_074_000
        self._stop = threading.Event()
        self._rng = np.random.default_rng()

    def start(self):
        self._stop.clear()
        threading.Thread(target=self._run, daemon=True).start()
        self.on_status(tr("Waterfall: symulacja"))

    def stop(self):
        self._stop.set()

    def set_center(self, hz):
        self._cf = hz

    def set_zoom(self, z):
        self._zoom = int(z)

    def _run(self):
        t = 0
        while not self._stop.wait(0.05):
            span = 30e6 / 2 ** self._zoom
            start = self._cf - span / 2
            f = start + (np.arange(WF_BINS) + 0.5) * span / WF_BINS
            db = -120 + 4 * self._rng.standard_normal(WF_BINS)
            for i, sig in enumerate((14_070_000, 14_074_500, 14_075_800, 14_080_000)):
                if (t // (20 + 7 * i)) % 3:
                    db += 40 * np.exp(-((f - sig) / 60) ** 2)
            self.on_row(db.astype(np.float32), start, span)
            t += 1
