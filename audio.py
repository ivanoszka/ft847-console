"""Źródła dźwięku dla dekodera: karta dźwiękowa i symulacja (Kiwi jest w kiwi.py).

Każde źródło: start(), stop(), on_audio(np.float32 próbki, fs), on_status(str).
"""
import threading
import time

import numpy as np

from i18n import tr

FS = 12000


def input_devices():
    """Lista (nazwa) urządzeń wejściowych z domyślnego API (MME) — bez duplikatów."""
    try:
        import sounddevice as sd
        api = sd.default.hostapi if sd.default.hostapi >= 0 else 0
        names = []
        for d in sd.query_devices():
            if d["max_input_channels"] > 0 and d["hostapi"] == api and d["name"] not in names:
                names.append(d["name"])
        return names
    except Exception:
        return []


def _lowpass_decimate(x, factor, state):
    """Prosty filtr FIR (okno Hamminga) + decymacja; state niesie ogon między kawałkami."""
    taps = state.get("taps")
    if taps is None:
        n = 16 * factor + 1
        t = np.arange(n) - n // 2
        h = np.sinc(t / factor * 0.9) * np.hamming(n)
        taps = state["taps"] = (h / h.sum()).astype(np.float32)
        state["tail"] = np.zeros(n - 1, np.float32)
        state["phase"] = 0
    y = np.convolve(np.concatenate([state["tail"], x]), taps, mode="valid")
    state["tail"] = np.concatenate([state["tail"], x])[-(len(taps) - 1):]
    start = (-state["phase"]) % factor
    out = y[start::factor]
    state["phase"] = (state["phase"] + len(y)) % factor
    return out


class CardAudio:
    def __init__(self, device, on_audio, on_status):
        self.device = device or None
        self.on_audio, self.on_status = on_audio, on_status
        self.stream = None
        self._dec = {}

    def start(self):
        try:
            import sounddevice as sd
        except Exception:
            self.on_status(tr("Audio: brak modułu sounddevice"))
            return
        dev = None
        try:
            sd.query_devices(kind="input")
        except Exception:
            self.on_status(tr("Audio: w systemie nie ma wejścia dźwięku"))
            return
        if self.device:
            for i, d in enumerate(sd.query_devices()):
                if d["name"] == self.device and d["max_input_channels"] > 0:
                    dev = i
                    break
            if dev is None:
                self.on_status(tr("Audio: nie ma urządzenia „{d}”", d=self.device))
                return
        err = None
        for rate in (12000, 48000, 24000, 96000):
            try:
                factor = rate // FS

                def cb(indata, frames, _t, _status, factor=factor):
                    x = indata[:, 0].astype(np.float32)
                    if factor > 1:
                        x = _lowpass_decimate(x, factor, self._dec)
                    self.on_audio(x, FS)

                self.stream = sd.InputStream(device=dev, channels=1, samplerate=rate, dtype="float32",
                                             blocksize=rate // 10, callback=cb)
                self.stream.start()
                name = self.device or tr("domyślne wejście")
                self.on_status(tr("Audio: {d} ({r} Hz)", d=name, r=rate))
                return
            except Exception as e:
                err = e
                self.stream = None
        self.on_status(tr("Audio: nie mogę otworzyć wejścia ({e})", e=err))

    def stop(self):
        if self.stream:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None


class SimAudio:
    """Sztuczny sygnał do testów: scenario() zwraca dict(kind='FT8'|'FT4'|'CW'|'RTTY'|None, center, mark_high)."""

    def __init__(self, scenario, on_audio, on_status):
        self.scenario, self.on_audio, self.on_status = scenario, on_audio, on_status
        self._stop = threading.Event()
        self._thread = None
        self.rng = np.random.default_rng()

    def start(self):
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="sim-audio")
        self._thread.start()
        self.on_status(tr("Audio: symulacja"))

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _ft_slot(self, kind, slot_start):
        import ftx
        proto = ftx.PROTOCOLS[kind]
        n = int(proto["slot"] * FS)
        x = np.zeros(n)
        msgs = ["CQ SP0SIM JO90", "CQ DL0SIM JO62", "SP0SIM DL0SIM -12", "DL0SIM SP0SIM R-09",
                "CQ DX OK0SIM JN79", "OK0SIM G0SIM IO91", "G0SIM OK0SIM RR73", "CQ POTA F0SIM JN18"]
        pick = self.rng.choice(len(msgs), 4, replace=False)
        freqs = self.rng.choice(np.arange(400, 2800, 120), 4, replace=False)
        for i, f in zip(pick, freqs):
            s = ftx.synth(ftx.tones_for(ftx.pack_message(msgs[i]), proto), proto, float(f))
            snr = self.rng.uniform(-15, 5)
            a = np.sqrt(2 * 10 ** (snr / 10) * 2500 / 6000) * 0.05
            i0 = int((0.5 + self.rng.uniform(-0.2, 0.3)) * FS)
            seg = s[:n - i0]
            x[i0:i0 + len(seg)] += a * seg
        return x

    def _run(self):
        import textmodes
        chunk = FS // 10
        t_next = time.time()
        cache = {"key": None, "wave": None, "pos": 0, "slot": None}
        while not self._stop.is_set():
            sc = self.scenario() or {}
            kind = sc.get("kind")
            now = time.time()
            out = self.rng.normal(0, 0.05, chunk)
            if kind in ("FT8", "FT4"):
                slot = 15.0 if kind == "FT8" else 7.5
                s0 = np.floor(now / slot) * slot
                key = (kind, s0)
                if cache["key"] != key:
                    cache.update(key=key, wave=self._ft_slot(kind, s0))
                i = int((now - s0) * FS)
                seg = cache["wave"][i:i + chunk]
                out[:len(seg)] += seg
            elif kind in ("CW", "RTTY"):
                key = (kind, round(sc.get("center", 1500)), sc.get("mark_high", True))
                if cache["key"] != key:
                    c = sc.get("center", 1500)
                    if kind == "CW":
                        w = textmodes.morse_audio("CQ CQ DE SP0SIM SP0SIM PSE K   ", 20, c + 37, amp=0.1)
                    else:
                        sh = 170
                        fm = c + 23 + (sh / 2 if sc.get("mark_high", True) else -sh / 2)
                        w = textmodes.rtty_audio("RYRYRY CQ CQ DE SP0SIM SP0SIM K\n", 45.45, sh, fm,
                                                 sc.get("mark_high", True), amp=0.1)
                    cache.update(key=key, wave=w, pos=0)
                w, p = cache["wave"], cache["pos"]
                idx = (p + np.arange(chunk)) % len(w)
                out += w[idx]
                cache["pos"] = (p + chunk) % len(w)
            self.on_audio(out.astype(np.float32), FS)
            t_next += chunk / FS
            delay = t_next - time.time()
            if delay < -1:
                t_next = time.time()
            elif delay > 0:
                self._stop.wait(delay)
