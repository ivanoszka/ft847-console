"""Dekodery strumieniowe CW i RTTY oraz rozpoznawanie emisji (AUTO).

Wejście: próbki float, 12 kHz, kawałkami dowolnej długości. Wyjście: tekst przez on_text(str).
Każdy dekoder sam znajduje ton (CW) albo parę tonów (RTTY) w zadanym oknie audio
i śledzi je (AFC).
"""
import numpy as np

FS = 12000


class Spectrum:
    """Wygładzone widmo mocy ostatnich ~0,34 s, liczone co 0,25 s."""

    N = 4096

    def __init__(self):
        self.buf = np.zeros(self.N, np.float32)
        self.pos = 0
        self.since = 0
        self.p = None
        self.slow = None            # widmo uśrednione z ~2,5 s (do rozpoznawania emisji)
        self.win = np.hanning(self.N).astype(np.float32)
        self.df = FS / self.N
        self.fresh = False

    def feed(self, x):
        n = len(x)
        if n >= self.N:
            self.buf[:] = x[-self.N:]
        else:
            self.buf = np.roll(self.buf, -n)
            self.buf[-n:] = x
        self.since += n
        self.fresh = False
        if self.since >= FS // 4:
            self.since = 0
            s = np.fft.rfft(self.buf * self.win)
            p = (s.real ** 2 + s.imag ** 2).astype(np.float32)
            self.p = p if self.p is None else 0.6 * self.p + 0.4 * p
            self.slow = p if self.slow is None else 0.9 * self.slow + 0.1 * p
            self.fresh = True

    def noise(self, lo=200, hi=3000):
        if self.p is None:
            return 1.0
        return float(np.median(self.p[int(lo / self.df):int(hi / self.df)])) + 1e-20

    def band(self, lo, hi):
        a, b = max(1, int(lo / self.df)), min(len(self.p) - 1, int(hi / self.df) + 1)
        return a, b


def _weighted_peak(p, a, b, df, center, hw):
    f = np.arange(a, b) * df
    w = p[a:b] / (1 + ((f - center) / hw) ** 2)
    i = int(np.argmax(w))
    return a + i


class ToneFilter:
    """Zmiksowanie tonu do zera i obwiednia w krokach `step` próbek (boxcar 2 kroki)."""

    def __init__(self, step, raw=False):
        self.step = step
        self.raw = raw              # True: zwracaj zespolone sumy kroków zamiast obwiedni
        self.freq = None
        self.phase = 0.0
        self.rest = np.zeros(0, np.float32)
        self.prev = 0j

    def set_freq(self, f):
        self.freq = f

    def run(self, x):
        x = np.concatenate([self.rest, x])
        nb = len(x) // self.step
        self.rest = x[nb * self.step:]
        if nb == 0 or self.freq is None:
            return np.zeros(0)
        x = x[:nb * self.step]
        w = 2 * np.pi * self.freq / FS
        ph = self.phase + w * np.arange(len(x))
        self.phase = float((self.phase + w * len(x)) % (2 * np.pi))
        z = (x * np.exp(-1j * ph)).reshape(nb, self.step).sum(1)
        if self.raw:
            return z
        zz = np.concatenate([[self.prev], z])
        self.prev = z[-1]
        return np.abs(zz[1:] + zz[:-1])


# ------------------------------------------------------------------ CW

MORSE = {
    ".-": "A", "-...": "B", "-.-.": "C", "-..": "D", ".": "E", "..-.": "F", "--.": "G", "....": "H",
    "..": "I", ".---": "J", "-.-": "K", ".-..": "L", "--": "M", "-.": "N", "---": "O", ".--.": "P",
    "--.-": "Q", ".-.": "R", "...": "S", "-": "T", "..-": "U", "...-": "V", ".--": "W", "-..-": "X",
    "-.--": "Y", "--..": "Z", "-----": "0", ".----": "1", "..---": "2", "...--": "3", "....-": "4",
    ".....": "5", "-....": "6", "--...": "7", "---..": "8", "----.": "9", ".-.-.-": ".", "--..--": ",",
    "..--..": "?", "-..-.": "/", "-...-": "=", ".-.-.": "+", "-....-": "-", "-.--.": "(", "-.--.-": ")",
    ".----.": "'", "---...": ":", "-.-.-.": ";", ".-..-.": '"', ".--.-.": "@", "...-.-": "<SK>",
    "...-.": "<SN>", ".-...": "<AS>", "-.-.-": "<KA>", "........": "<HH>",
}


class CWDecoder:
    STEP = 60                       # 5 ms

    def __init__(self, on_text):
        self.on_text = on_text
        self.spec = Spectrum()
        self.tf = ToneFilter(self.STEP, raw=True)
        self.zhist = np.zeros(0, complex)
        self.fixed_k = 0
        self.center, self.hw = 700.0, 300.0
        self.tone = None
        self.raw = np.zeros(0, np.float32)
        self.hist = []              # obwiednia z ostatnich ~2 s
        self.thr = None
        self.squelch = True
        self.state = False
        self.run_len = 0            # ile kroków trwa bieżący stan
        self.pending = 0            # kroki przeciwnego stanu (odbijanie)
        self.dot = 12.0             # kropka w krokach 5 ms (60 ms = 20 WPM)
        self.sym = ""
        self.marks = []
        self.space_done = True
        self.level = 0.0

    def set_window(self, center, hw):
        if (center, hw) != (self.center, self.hw):
            self.center, self.hw = center, hw
            self.tone = None

    @property
    def wpm(self):
        return 1200 / (self.dot * 5)

    def info(self):
        if self.tone is None:
            return dict(tone=None, wpm=None, sig=False)
        return dict(tone=self.tone, wpm=round(self.wpm), sig=not self.squelch)

    def feed(self, x):
        self.spec.feed(x)
        data = x
        if self.spec.fresh and self._track():
            data = np.concatenate([self.raw, x])     # nowy sygnał: zdekoduj też jego początek
            self.dot = self._prescan(data)
        self.raw = np.concatenate([self.raw, x])[-2 * FS:]
        self._demod(data)

    def _prescan(self, data):
        # wstępne oszacowanie szybkości na buforze, krótkim filtrem
        t = CWDecoder(lambda _c: None)
        t.tone, t.fixed_k = self.tone, 2
        t.tf.set_freq(self.tone)
        t._demod(data)
        return t.dot if len(t.marks) >= 4 else self.dot

    def _demod(self, data):
        z = self.tf.run(data)
        if not len(z):
            return
        # filtr dopasowany do szybkości: okno ~ pół kropki (min. 10 ms)
        k = self.fixed_k or int(max(2, min(12, round(self.dot / 2))))
        zz = np.concatenate([self.zhist, z])
        c = np.cumsum(np.concatenate([[0], zz]))
        env = np.abs(c[k:] - c[:-k])[-len(z):] if len(zz) >= k else np.abs(zz)
        self.zhist = zz[-12:]
        for e in env:
            self._tick(float(e))

    def _track(self):
        p = self.spec.p
        a, b = self.spec.band(self.center - self.hw, self.center + self.hw)
        k = _weighted_peak(p, a, b, self.spec.df, self.center, self.hw)
        nz = self.spec.noise()
        if p[k] < nz * 8:
            return False
        # interpolacja paraboliczna
        y0, y1, y2 = np.log(p[k - 1] + 1e-20), np.log(p[k] + 1e-20), np.log(p[k + 1] + 1e-20)
        d = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2) if (y0 - 2 * y1 + y2) != 0 else 0
        f = (k + d) * self.spec.df
        if self.tone is None or abs(f - self.tone) > 25:
            # nowy sygnał: przeskocz tylko, gdy nowy pik jest wyraźnie silniejszy od starego
            if self.tone is not None:
                kt = int(round(self.tone / self.spec.df))
                if p[kt - 2:kt + 3].max() > 0.3 * p[k]:
                    return False
            self.tone = f
            self.tf = ToneFilter(self.STEP, raw=True)
            self.zhist = np.zeros(0, complex)
            self.tf.set_freq(f)
            self.hist.clear()
            self.marks.clear()
            self.sym = ""
            self.state, self.run_len, self.pending = False, 0, 0
            return True
        if abs(f - self.tone) > 3:
            self.tone += 0.3 * (f - self.tone)
            self.tf.set_freq(self.tone)
        return False

    def _tick(self, e):
        self.hist.append(e)
        if len(self.hist) > 400:
            del self.hist[:len(self.hist) - 400]
        if len(self.hist) % 10 == 0 and len(self.hist) >= 60:
            h = np.asarray(self.hist)
            hi, lo = np.percentile(h, 92), np.percentile(h, 25)
            self.squelch = hi < 3.0 * lo + 1e-12
            self.thr = (lo + hi) / 2
            self.level = hi
        if self.thr is None:
            return
        on = e > self.thr * (0.85 if self.state else 1.15)
        if self.squelch:
            on = False
        if on != self.state:
            self.pending += 1
            if self.pending >= 2:              # 10 ms bez odbić
                self._edge(self.run_len)
                self.state = on
                self.run_len = self.pending
                self.pending = 0
                return
        else:
            self.pending = 0
        self.run_len += 1
        if not self.state:
            self._gap_check(self.run_len)

    def _edge(self, length):
        if self.state:                          # koniec znaku elementarnego
            if length > 12 * self.dot:          # nośna, nie kropka/kreska
                self.sym = ""
                return
            if length < 0.35 * self.dot:        # zakłócenie
                return
            self.marks.append(length)
            del self.marks[:-24]
            self._estimate_speed()
            self.sym += "." if length < 2 * self.dot else "-"
            self.space_done = False

    def _estimate_speed(self):
        # podział długości znaków na krótkie (kropki) i długie (kreski) wokół średniej geometrycznej
        m = np.asarray(self.marks, float)
        if len(m) < 3:
            return
        lo, hi = np.percentile(m, 15), np.percentile(m, 85)
        if hi > 2.2 * lo:
            cut = np.sqrt(lo * hi)
            dots, dashes = m[m < cut], m[m >= cut]
            est = (dots.sum() + dashes.sum() / 3) / (len(dots) + len(dashes))
        elif hi < 1.6 * self.dot:              # same kropki
            est = float(np.median(m))
        elif lo > 2.2 * self.dot:              # same kreski
            est = float(np.median(m)) / 3
        else:
            return
        k = 0.5 if len(m) < 10 else 0.2
        self.dot = min(48.0, max(4.0, (1 - k) * self.dot + k * est))

    def _gap_check(self, gap):
        if self.sym and gap > 2.2 * self.dot:
            ch = MORSE.get(self.sym)
            if ch is None:
                ch = "_" if len(self.sym) <= 8 else ""
            self.sym = ""
            if ch:
                self.on_text(ch)
        elif not self.sym and not self.space_done and gap > 5.5 * self.dot:
            self.space_done = True
            self.on_text(" ")


# ------------------------------------------------------------------ RTTY

LTRS = ["", "E", "\n", "A", " ", "S", "I", "U", "", "D", "R", "J", "N", "F", "C", "K",
        "T", "Z", "L", "W", "H", "Y", "P", "Q", "O", "B", "G", None, "M", "X", "V", None]
FIGS = ["", "3", "\n", "-", " ", "'", "8", "7", "", "", "4", "", ",", "!", ":", "(",
        "5", "+", ")", "2", "#", "6", "0", "1", "9", "?", "&", None, ".", "/", "=", None]
RTTY_PRESETS = [(45.45, 170), (50.0, 170), (50.0, 450), (50.0, 850), (75.0, 170), (50.0, 85)]


class _Uart:
    """Asynchroniczny odbiornik 5-bitowy: start (space), 5 bitów LSB first, stop (mark)."""

    def __init__(self, spb, on_char):
        self.spb = spb              # próbek dyskryminatora na bit (8)
        self.on_char = on_char
        self.state = "idle"
        self.cnt = 0
        self.bits = []
        self.prev = 1.0
        self.ok = 0.5               # średnia skuteczność ramek (do wyboru polaryzacji)

    def feed(self, d):
        for v in d:
            if self.state == "idle":
                if v < 0 <= self.prev:
                    self.state, self.cnt = "start", 0
            elif self.state == "start":
                self.cnt += 1
                if self.cnt >= self.spb // 2:
                    if v < 0:
                        self.state, self.cnt, self.bits = "data", 0, []
                    else:
                        self.state = "idle"
            elif self.state == "data":
                self.cnt += 1
                if self.cnt >= self.spb:
                    self.cnt = 0
                    self.bits.append(1 if v > 0 else 0)
                    if len(self.bits) == 5:
                        self.state = "stop"
            elif self.state == "stop":
                self.cnt += 1
                if self.cnt >= self.spb:
                    good = v > 0
                    self.ok = 0.85 * self.ok + 0.15 * (1.0 if good else 0.0)
                    if good:
                        code = sum(b << i for i, b in enumerate(self.bits))
                        self.on_char(code)
                    self.state = "idle"
            self.prev = v


class RTTYDecoder:
    def __init__(self, on_text, baud=45.45, shift=170):
        self.on_text = on_text
        self.spec = Spectrum()
        self.center, self.hw = 1500.0, 500.0
        self.mark_high = True       # w USB znak (mark) jest wyższym tonem
        self.set_params(baud, shift)

    def set_params(self, baud, shift):
        self.baud, self.shift = baud, shift
        # USOS (po spacji wracaj do liter) — zwyczaj krótkofalowców; DWD (450 Hz) go nie używa
        self.usos = shift < 400
        self.spb = 8
        self.step = max(1, int(round(FS / (baud * self.spb))))
        self.f_lo = self.f_hi = None
        self.tm = ToneFilter(self.step)
        self.ts = ToneFilter(self.step)
        self.uarts = [_Uart(self.spb, lambda c: self._char(0, c)), _Uart(self.spb, lambda c: self._char(1, c))]
        self.use = 0
        self.figs = [False, False]
        self.nl = 0
        self.sig = False
        self.raw = np.zeros(0, np.float32)

    def set_window(self, center, hw, mark_high=True):
        if (center, hw, mark_high) != (self.center, self.hw, self.mark_high):
            self.center, self.hw, self.mark_high = center, hw, mark_high
            self.f_lo = None

    def info(self):
        if self.f_lo is None:
            return dict(tones=None, sig=False)
        return dict(tones=(self.f_lo, self.f_hi), sig=self.sig, rev=self.use == 1)

    def feed(self, x):
        self.spec.feed(x)
        data = x
        if self.spec.fresh and self._track():
            data = np.concatenate([self.raw, x])     # nowy sygnał: zdekoduj też jego początek
        self.raw = np.concatenate([self.raw, x])[-2 * FS:]
        if self.f_lo is None:
            return
        m = self.tm.run(data)
        s = self.ts.run(data)
        n = min(len(m), len(s))
        if not n:
            return
        m, s = m[:n], s[:n]
        pm, ps = m * m, s * s
        d = (pm - ps) / (pm + ps + 1e-20)
        if not self.mark_high:
            d = -d
        self.uarts[0].feed(d)
        self.uarts[1].feed(-d)
        a, b = self.uarts[0].ok, self.uarts[1].ok
        if self.use == 0 and b > a + 0.25:
            self.use = 1
        elif self.use == 1 and a > b + 0.25:
            self.use = 0

    def _track(self):
        p = self.spec.p
        df = self.spec.df
        sh = int(round(self.shift / df))
        a, b = self.spec.band(self.center - self.hw, self.center + self.hw - self.shift)
        if b - a < 2:
            return False
        lo = p[a:b]
        hi = p[a + sh:b + sh]
        pair = np.minimum(lo, hi)
        f = (np.arange(a, b) * df + self.shift / 2)
        w = pair / (1 + ((f - self.center) / self.hw) ** 2)
        i = int(np.argmax(w))
        nz = self.spec.noise()
        self.sig = pair[i] > nz * 6
        if not self.sig:
            return False
        flo = (a + i) * df
        if self.f_lo is None or abs(flo - self.f_lo) > 20:
            if self.f_lo is not None:
                k = int(round(self.f_lo / df))
                if min(p[k - 1:k + 2].max(), p[k + sh - 1:k + sh + 2].max()) > 0.3 * pair[i]:
                    return False
            self.f_lo, self.f_hi = flo, flo + self.shift
            self.tm, self.ts = ToneFilter(self.step), ToneFilter(self.step)
            self.tm.set_freq(self.f_hi)
            self.ts.set_freq(self.f_lo)
            for u in self.uarts:
                u.state, u.prev = "idle", 1.0
            return True
        if abs(flo - self.f_lo) > 2:
            self.f_lo += 0.3 * (flo - self.f_lo)
            self.f_hi = self.f_lo + self.shift
            self.tm.set_freq(self.f_hi)
            self.ts.set_freq(self.f_lo)
        return False

    def _char(self, which, code):
        if code == 27:
            self.figs[which] = True
            return
        if code == 31:
            self.figs[which] = False
            return
        ch = (FIGS if self.figs[which] else LTRS)[code]
        if ch == " " and self.usos:
            self.figs[which] = False       # USOS: spacja wraca do liter
        if which != self.use or not ch or not self.sig:
            return
        if ch == "\n":
            self.nl += 1
            if self.nl > 2:
                return
        else:
            self.nl = 0
        self.on_text(ch)


# ------------------------------------------------------------------ AUTO

def classify(spec, center, hw):
    """Zgrubne rozpoznanie emisji w oknie audio: 'RTTY', 'CW' albo None."""
    if spec.slow is None:
        return None
    p, df = spec.slow, spec.df
    lo_b, hi_b = int(200 / df), int(3000 / df)
    nz = float(np.median(p[lo_b:hi_b])) + 1e-20
    a, b = spec.band(center - hw, center + hw)
    k = _weighted_peak(p, a, b, df, center, hw)
    if p[k] < nz * 10:
        return None
    best, best_shift = 0.0, None
    for shift in (170, 450, 850):
        sh = int(round(shift / df))
        for kk, other in ((k, k + sh), (k - sh, k)):
            if kk < 2 or other + 2 >= len(p):
                continue
            pr = min(p[kk - 1:kk + 2].max(), p[other - 1:other + 2].max())
            mid = p[kk + 3:other - 2].mean() if other - kk > 6 else nz
            if pr > nz * 6 and pr > 3 * mid and pr / p[k] > best:
                best, best_shift = pr / p[k], shift
    spec.rtty_shift = best_shift if best > 0.08 else None
    if best > 0.08:
        return "RTTY"
    # CW: wąski pik, sąsiedztwo puste
    side = np.r_[p[max(0, k - 40):k - 6], p[k + 7:k + 41]]
    if len(side) and p[k] > 8 * np.median(side):
        return "CW"
    return None


# ------------------------------------------------------------------ generatory testowe

def morse_audio(text, wpm, f, fs=FS, amp=0.5):
    dot = int(fs * 1.2 / wpm)
    inv = {v: k for k, v in MORSE.items() if len(v) == 1}
    out = []
    t_rise = int(0.004 * fs)
    ramp = np.sin(np.linspace(0, np.pi / 2, t_rise)) ** 2

    def tone(n):
        s = np.ones(n)
        s[:t_rise] *= ramp
        s[-t_rise:] *= ramp[::-1]
        return s

    for word in text.upper().split():
        for ch in word:
            code = inv.get(ch)
            if not code:
                continue
            for el in code:
                out.append(tone(dot if el == "." else 3 * dot))
                out.append(np.zeros(dot))
            out.append(np.zeros(2 * dot))
        out.append(np.zeros(4 * dot))
    env = np.concatenate(out) if out else np.zeros(0)
    return amp * env * np.sin(2 * np.pi * f * np.arange(len(env)) / fs)


def rtty_audio(text, baud, shift, f_mark, mark_high=True, fs=FS, amp=0.5, phase=0.0):
    ltr = {c: i for i, c in enumerate(LTRS) if c}
    fig = {c: i for i, c in enumerate(FIGS) if c and c not in ltr}
    bits = [1] * 30
    figs = False

    def put(code):
        bits.extend([0] + [(code >> i) & 1 for i in range(5)] + [1, 1])

    for ch in text.upper():
        if ch in (" ", "\n"):
            put(ltr[ch])
            figs = False                # odbiornik z USOS wraca po spacji do liter
        elif ch in ltr:
            if figs:
                put(31)
                figs = False
            put(ltr[ch])
        elif ch in fig:
            if not figs:
                put(27)
                figs = True
            put(fig[ch])
    bits += [1] * 10
    spb = fs / baud
    n = int(len(bits) * spb)
    idx = (np.arange(n) / spb).astype(int)
    b = np.array(bits)[idx]
    f_space = f_mark - shift if mark_high else f_mark + shift
    f = np.where(b == 1, f_mark, f_space)
    ph = phase + 2 * np.pi * np.cumsum(f) / fs
    return amp * np.sin(ph)
