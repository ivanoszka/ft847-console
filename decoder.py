"""Silnik dekodera: wybiera źródło dźwięku, emisję (AUTO/CW/RTTY/FT8/FT4) i stroi kanał audio.

Wywołania zwrotne (z wątku dekodera — w GUI przez sygnały Qt):
    on_text(str)                     tekst CW/RTTY, znak po znaku
    on_ft(list[dict], mode, slot_t)  wyniki jednego okna FT8/FT4 (pola: snr, dt, freq, text, rf, here)
    on_status(dict)                  stan: mode, auto, detail, sig
    on_marks(list[float])            częstotliwości RF do zaznaczenia na wodospadzie
"""
import queue
import threading
import time

import numpy as np

import ftx
import textmodes
from audio import CardAudio, SimAudio
from i18n import tr
from kiwi import KiwiAudio

FS = 12000
MODES = ("AUTO", "CW", "RTTY", "FT8", "FT4")

# częstotliwości wywoławcze (dial, USB) — pasmo FT obejmuje dial … dial+3 kHz
FT8_DIALS = (1840000, 3573000, 5357000, 7074000, 10136000, 14074000, 18100000, 21074000, 24915000,
             28074000, 50313000, 50323000, 144174000, 432174000)
FT4_DIALS = (3575000, 7047500, 10140000, 14080000, 18104000, 21140000, 24919000, 28180000, 50318000,
             144170000, 432170000)


def ft_dial(freq):
    """(tryb, dial) gdy freq leży w podpaśmie FT8/FT4, inaczej (None, None)."""
    for mode, dials in (("FT4", FT4_DIALS), ("FT8", FT8_DIALS)):
        for d in dials:
            if d - 500 <= freq <= d + 3200:
                return mode, d
    return None, None


class _Clock:
    """Czas bezwzględny próbek: kotwica wygładzana względem czasu nadejścia."""

    def __init__(self):
        self.anchor = None          # czas próbki o indeksie 0
        self.n = 0

    def add(self, count, arrival):
        self.n += count
        expected = None if self.anchor is None else self.anchor + self.n / FS
        if expected is None or abs(arrival - expected) > 0.5:
            self.anchor = arrival - self.n / FS
        else:
            self.anchor += 0.02 * (arrival - expected)


class DecoderEngine:
    def __init__(self, cfg, on_text, on_ft, on_status, on_marks):
        self.cfg = cfg
        self.on_text, self.on_ft, self.on_status, self.on_marks = on_text, on_ft, on_status, on_marks
        self.q = queue.Queue(maxsize=400)
        self._stop = threading.Event()
        self._thread = None
        self.src = None
        self._lock = threading.Lock()
        self.freq, self.rmode = 0, "USB"
        self.user_mode = cfg.get("dec_mode", "AUTO")
        baud, shift = self._rtty_cfg()
        self.rtty_baud, self.rtty_shift = baud, shift
        # stan wątku
        self.cw = textmodes.CWDecoder(self._text)
        self.rtty = textmodes.RTTYDecoder(self._text, baud, shift)
        self.spec = textmodes.Spectrum()
        self.hashes = ftx.CallHash()
        self.eff = None
        self.votes = []
        self.shift_votes = []
        self.ring = np.zeros(45 * FS, np.float32)
        self.ring_n = 0             # ile próbek łącznie trafiło do bufora
        self.clock = _Clock()
        self.done_slot = None
        self.last_freq = None
        self.last_status = 0.0
        self.kiwi_carrier = 0
        self.need_nl = False

    def _rtty_cfg(self):
        try:
            b, s = self.cfg.get("dec_rtty", "45.45/170").split("/")
            return float(b), int(s)
        except ValueError:
            return 45.45, 170

    # --- sterowanie z GUI ---
    def start(self):
        kind = self.cfg.get("dec_source", "kiwi")
        if kind == "card":
            self.src = CardAudio(self.cfg.get("dec_device", ""), self.feed, self._src_status)
        elif kind == "sim" or self.cfg.get("wf_source") == "sim":
            self.src = SimAudio(self._sim_scenario, self.feed, self._src_status)
        elif self.cfg.get("kiwi_host"):
            self.src = KiwiAudio(self.cfg["kiwi_host"], self.cfg["kiwi_port"], self.cfg.get("kiwi_password", ""),
                                 self.feed, self._src_status, tls=self.cfg.get("kiwi_tls", False))
        else:
            self.src = None
            self._src_status(tr("Audio: wybierz odbiornik Kiwi albo kartę dźwiękową w ustawieniach"))
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="decoder")
        self._thread.start()
        if self.src:
            self._retune()
            self.src.start()

    def stop(self):
        self._stop.set()
        if self.src:
            self.src.stop()
        if self._thread:
            self._thread.join(timeout=3)
        self.src = None

    def set_radio(self, freq, mode):
        with self._lock:
            self.freq, self.rmode = int(freq), mode or "USB"
        self._retune()

    def set_mode(self, m):
        with self._lock:
            self.user_mode = m
        self._retune()

    def set_rtty(self, baud, shift):
        with self._lock:
            self.rtty_baud, self.rtty_shift = baud, shift

    def feed(self, pcm, fs):
        try:
            self.q.put_nowait((pcm, time.time()))
        except queue.Full:
            pass

    # --- pomocnicze ---
    def _src_status(self, s):
        import logging
        logging.info("dekoder: %s", s)
        self.status_src = s
        self._emit_status(force=True)

    def _is_kiwi(self):
        return isinstance(self.src, (KiwiAudio, SimAudio))

    def _snapshot(self):
        with self._lock:
            return self.freq, self.rmode, self.user_mode

    def _wanted(self, freq, rmode, user_mode):
        """Emisja do dekodowania (bez głosowania widma): FT8/FT4/CW/RTTY albo None (= rozpoznaj)."""
        if user_mode != "AUTO":
            return user_mode
        ftm, _ = ft_dial(freq)
        if ftm:
            return ftm
        return None             # CW/RTTY rozpoznaje widmo (radio w CW też może słuchać RTTY)

    def _window(self, mode, rmode):
        """(środek, półszerokość, mark_high) okna audio, w którym szukać sygnału."""
        if self._is_kiwi():
            return 1500.0, (400.0 if mode == "CW" else 600.0), True
        if rmode.startswith("CW"):
            return float(self.cfg.get("cw_pitch", 700)), (250.0 if mode == "CW" else 500.0), True
        return 1500.0, 1200.0, not rmode.startswith("LSB")

    def _retune(self):
        if not isinstance(self.src, KiwiAudio):
            return
        freq, rmode, um = self._snapshot()
        if not freq:
            return
        want = self._wanted(freq, rmode, um)
        if want in ("FT8", "FT4"):
            _m, d = ft_dial(freq)
            carrier = d or freq
            self.src.tune(carrier, "usb", 100, 3100)
        else:
            carrier = freq - 1500
            self.src.tune(carrier, "usb", 300, 2700)
        self.kiwi_carrier = carrier

    def _sim_scenario(self):
        freq, rmode, um = self._snapshot()
        want = self._wanted(freq, rmode, um) or ("CW" if rmode.startswith("CW") else "RTTY")
        return dict(kind=want, center=1500.0, mark_high=True)

    def _audio_to_rf(self, a):
        freq, rmode, _ = self._snapshot()
        if self._is_kiwi():
            base = self.kiwi_carrier if isinstance(self.src, KiwiAudio) else (
                (ft_dial(freq)[1] or freq) if self.eff in ("FT8", "FT4") else freq - 1500)
            return base + a
        if rmode.startswith("LSB"):
            return freq - a
        if rmode.startswith("CWR"):
            return freq - (a - self.cfg.get("cw_pitch", 700))
        if rmode.startswith("CW"):
            return freq + (a - self.cfg.get("cw_pitch", 700))
        return freq + a

    def _text(self, s):
        if self.need_nl:
            self.need_nl = False
            self.on_text("\n")
        self.on_text(s)

    # --- wątek ---
    def _run(self):
        self.status_src = ""
        while not self._stop.is_set():
            try:
                pcm, t = self.q.get(timeout=0.1)
            except queue.Empty:
                pcm = None
            if pcm is not None:
                self._ingest(pcm, t)
            try:
                self._step(pcm)
            except Exception as e:      # dekoder nie może położyć programu
                import logging
                logging.exception("decoder: %s", e)
            self._emit_status()

    def _ingest(self, pcm, t):
        n = len(pcm)
        if n >= len(self.ring):
            pcm = pcm[-len(self.ring):]
            n = len(pcm)
        pos = self.ring_n % len(self.ring)
        first = min(n, len(self.ring) - pos)
        self.ring[pos:pos + first] = pcm[:first]
        self.ring[:n - first] = pcm[first:]
        self.ring_n += n
        self.clock.add(n, t)
        self.spec.feed(pcm)

    def _step(self, pcm):
        freq, rmode, um = self._snapshot()
        want = self._wanted(freq, rmode, um)
        center, hw, mh = self._window(want or "AUTO", rmode)
        if want is None:
            if pcm is not None and self.spec.fresh:
                v = textmodes.classify(self.spec, center, hw)
                self.votes = (self.votes + [v])[-6:]
                sh = getattr(self.spec, "rtty_shift", None) if v == "RTTY" else None
                self.shift_votes = (self.shift_votes + [sh])[-4:]
                if sh and sh != self.rtty_shift and self.shift_votes.count(sh) >= 3:
                    # AUTO: przesuw z widma, szybkość typowa dla niego (170 Hz → 45,45 Bd, 450/850 → 50 Bd)
                    with self._lock:
                        self.rtty_shift, self.rtty_baud = sh, (45.45 if sh == 170 else 50.0)
            counts = {m: self.votes.count(m) for m in ("CW", "RTTY")}
            best = max(counts, key=counts.get)
            if counts[best] >= 3 and (self.eff not in ("CW", "RTTY") or counts[best] > counts.get(self.eff, 0) + 1):
                want = best
            elif self.eff in ("CW", "RTTY") and counts.get(self.eff, 0) >= 1:
                want = self.eff
            elif rmode.startswith("CW") and counts["RTTY"] < 3:
                want = "CW"         # radio w CW i brak pary tonów RTTY: zakładamy CW
        if want != self.eff:
            self.eff = want
            self.need_nl = True
            self.cw = textmodes.CWDecoder(self._text)
            self.rtty = textmodes.RTTYDecoder(self._text, self.rtty_baud, self.rtty_shift)
            self.done_slot = None
            self.on_marks([])
        if freq != self.last_freq:
            if self.last_freq is not None and abs(freq - self.last_freq) > 30:
                self.need_nl = True
                self.cw.tone = None
                self.rtty.f_lo = None
                self.votes.clear()
            self.last_freq = freq
        if (self.rtty.baud, self.rtty.shift) != (self.rtty_baud, self.rtty_shift):
            self.rtty.set_params(self.rtty_baud, self.rtty_shift)
            self.need_nl = True
        if self.eff == "CW":
            self.cw.set_window(center, hw)
            if pcm is not None:
                self.cw.feed(pcm)
                if self.spec.fresh:
                    self.on_marks([self._audio_to_rf(self.cw.tone)] if self.cw.tone else [])
        elif self.eff == "RTTY":
            self.rtty.set_window(center, hw, mh)
            if pcm is not None:
                self.rtty.feed(pcm)
                if self.spec.fresh:
                    tn = self.rtty.info()["tones"]
                    self.on_marks([self._audio_to_rf(f) for f in tn] if tn else [])
        elif self.eff in ("FT8", "FT4"):
            self._ft_step(freq)

    def _ft_step(self, freq):
        proto = ftx.PROTOCOLS[self.eff]
        slot = proto["slot"]
        if self.clock.anchor is None:
            return
        now_audio = self.clock.anchor + self.ring_n / FS        # czas ostatniej próbki
        s0 = np.floor(now_audio / slot) * slot - slot            # ostatnie pełne okno
        if self.done_slot is not None and s0 <= self.done_slot:
            return
        if now_audio < s0 + slot + 0.2:
            return
        self.done_slot = s0
        i_start = int(round((s0 - self.clock.anchor) * FS))
        i_end = i_start + int(slot * FS)
        have_from = max(0, self.ring_n - len(self.ring))
        a, b = max(i_start, have_from), min(i_end, self.ring_n)
        if b - a < 0.75 * slot * FS:
            return
        idx = np.arange(a, b) % len(self.ring)
        x = self.ring[idx]
        t_first = (a - i_start) / FS
        res = ftx.FTXDecoder(proto, self.hashes).decode(x, t_start=t_first)
        for r in res:
            r["rf"] = self._audio_to_rf(r["freq"])
            r["here"] = abs(r["rf"] - freq) < 50 + proto["tones"] * FS / proto["sym"]
        self.on_ft(res, self.eff, s0)
        self.ft_count = len(res)

    def _emit_status(self, force=False):
        now = time.monotonic()
        if not force and now - self.last_status < 0.5:
            return
        self.last_status = now
        _f, _r, um = self._snapshot()
        st = dict(mode=self.eff, auto=um == "AUTO", src=getattr(self, "status_src", ""), detail="", sig=False)
        if self.eff == "CW":
            i = self.cw.info()
            st["sig"] = i["sig"]
            if i["tone"]:
                st["detail"] = f"{i['tone']:.0f} Hz · {i['wpm']} WPM"
        elif self.eff == "RTTY":
            i = self.rtty.info()
            st["sig"] = i["sig"]
            st["rtty"] = f"{self.rtty_baud:g}/{self.rtty_shift}"
            st["detail"] = f"{self.rtty_baud:g} Bd / {self.rtty_shift} Hz"
            if i.get("rev"):
                st["detail"] += " · REV"
        elif self.eff in ("FT8", "FT4"):
            slot = ftx.PROTOCOLS[self.eff]["slot"]
            left = slot - (time.time() % slot)
            st["detail"] = tr("okno za {s} s", s=f"{left:.0f}")
            st["sig"] = True
        self.on_status(st)
