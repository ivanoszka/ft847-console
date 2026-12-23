"""FT8 / FT4: koder (do symulacji i testów) i dekoder w numpy.

Algorytm wzorowany na ft8_lib (Kārlis Goba, MIT) i WSJT-X: szukanie wzorców Costasa
w spektrogramie, miękkie bity z mocy tonów, dekoder LDPC(174,91) metodą propagacji
przekonań, sprawdzenie CRC-14, rozpakowanie 77-bitowej wiadomości.
"""
import numpy as np

import ft8const as K

FS = 12000

FT8 = dict(name="FT8", sym=1920, tones=8, nn=79, slot=15.0, bt=2.0,
           sync=[(p, K.FT8_COSTAS[i]) for b in (0, 36, 72) for i, p in enumerate(range(b, b + 7))],
           sync_blocks=[(b, 7) for b in (0, 36, 72)],
           data=[k + (7 if k < 29 else 14) for k in range(58)], gray=K.FT8_GRAY, bits=3)
FT4 = dict(name="FT4", sym=576, tones=4, nn=105, slot=7.5, bt=1.0,
           sync=[(p, K.FT4_COSTAS[g][i]) for g, b in enumerate((1, 34, 67, 100))
                 for i, p in enumerate(range(b, b + 4))],
           sync_blocks=[(b, 4) for b in (1, 34, 67, 100)],
           data=[k + (5 if k < 29 else 9 if k < 58 else 13) for k in range(87)], gray=K.FT4_GRAY, bits=2)
PROTOCOLS = {"FT8": FT8, "FT4": FT4}

# ---------------------------------------------------------------- bity / CRC / LDPC

N_LDPC, K_LDPC, M_LDPC = 174, 91, 83
_GEN = np.array([[int(b) for b in bin(int(h, 16))[2:].zfill(96)[:91]] for h in K.LDPC_GENERATOR], np.uint8)
_FT4_XOR = np.unpackbits(np.frombuffer(K.FT4_XOR, np.uint8))[:77]


def int_to_bits(v, n):
    return np.array([(v >> (n - 1 - i)) & 1 for i in range(n)], np.uint8)


def bits_to_int(bits):
    v = 0
    for b in bits:
        v = (v << 1) | int(b)
    return v


def crc14(bits77):
    """CRC-14 (wielomian 0x2757) z 77 bitów + 5 zer, jak w WSJT-X / ft8_lib."""
    buf = bytearray(12)
    for i, b in enumerate(bits77):
        if b:
            buf[i // 8] |= 0x80 >> (i % 8)
    rem = 0
    for i in range(82):
        if i % 8 == 0:
            rem ^= buf[i // 8] << 6
        rem = ((rem << 1) ^ 0x2757) if rem & 0x2000 else (rem << 1)
    return rem & 0x3FFF



def ldpc_encode(bits91):
    parity = (_GEN.astype(np.int32) @ bits91.astype(np.int32)) & 1
    return np.concatenate([bits91, parity.astype(np.uint8)])


def _edges():
    ev, ec = [], []
    for m, row in enumerate(K.LDPC_NM):
        for n in row:
            if n:
                ev.append(n - 1)
                ec.append(m)
    ev, ec = np.array(ev), np.array(ec)
    E = len(ev)
    var_edges = np.array([np.where(ev == n)[0] for n in range(N_LDPC)])          # (174, 3)
    chk_edges = np.full((M_LDPC, 7), E)                                           # E = pusta krawędź
    chk_vars = np.full((M_LDPC, 7), N_LDPC)                                       # N = bit zawsze 0
    for m in range(M_LDPC):
        idx = np.where(ec == m)[0]
        chk_edges[m, :len(idx)] = idx
        chk_vars[m, :len(idx)] = ev[idx]
    return ev, ec, var_edges, chk_edges, chk_vars


_EV, _EC, _VAR_EDGES, _CHK_EDGES, _CHK_VARS = _edges()


def ldpc_check(bits174):
    b = np.concatenate([bits174, np.zeros(bits174.shape[:-1] + (1,), np.uint8)], axis=-1)
    return (b[..., _CHK_VARS].sum(-1) & 1).sum(-1)


def bp_decode(llr, iters=30):
    """Propagacja przekonań dla wielu kandydatów naraz. llr > 0 oznacza bit 1.
    Zwraca (bity (C,174), liczba niespełnionych kontroli (C,))."""
    C = llr.shape[0]
    E = len(_EV)
    tov = np.zeros((C, E))
    best = np.zeros((C, N_LDPC), np.uint8)
    best_err = np.full(C, M_LDPC)
    done = np.zeros(C, bool)
    for _ in range(iters):
        tot = llr + tov[:, _VAR_EDGES].sum(-1)
        hard = (tot > 0).astype(np.uint8)
        err = ldpc_check(hard)
        better = (err < best_err) & ~done
        best[better] = hard[better]
        best_err[better] = err[better]
        done |= err == 0
        if done.all():
            break
        tnm = tot[:, _EV] - tov
        toc = np.tanh(np.clip(-tnm / 2, -20, 20))
        mag = np.log(np.clip(np.abs(toc), 1e-12, 1.0))
        neg = toc < 0
        mag_p = np.concatenate([mag, np.zeros((C, 1))], 1)
        neg_p = np.concatenate([neg, np.zeros((C, 1), bool)], 1)
        sum_mag = mag_p[:, _CHK_EDGES].sum(-1)                  # (C, 83)
        par_neg = neg_p[:, _CHK_EDGES].sum(-1) & 1
        ex_mag = sum_mag[:, _EC] - mag
        ex_neg = par_neg[:, _EC] ^ neg
        tmn = np.exp(ex_mag) * np.where(ex_neg, -1.0, 1.0)
        tov = -2 * np.arctanh(np.clip(tmn, -0.9999999, 0.9999999))
    return best, best_err


# ---------------------------------------------------------------- tablice znaków

T_FULL = " 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ+-./?"
T_ANSS = " 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ/"
T_ANS = " 0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
T_LS = " ABCDEFGHIJKLMNOPQRSTUVWXYZ"
T_AN = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
T_NUM = "0123456789"

NTOKENS, MAX22, MAXGRID4 = 2063592, 4194304, 32400


class CallHash:
    """Pamięć znaków wywoławczych, żeby rozwijać skróty <...> w wiadomościach."""

    def __init__(self):
        self.h22, self.h12, self.h10 = {}, {}, {}

    @staticmethod
    def hash22(call):
        n58 = 0
        c = call[:11].ljust(11)
        for ch in c:
            j = T_ANSS.find(ch)
            if j < 0:
                return None
            n58 = 38 * n58 + j
        return ((47055833459 * n58) % (1 << 64)) >> (64 - 22)

    def save(self, call):
        h = self.hash22(call)
        if h is None:
            return
        self.h22[h] = call
        self.h12[h >> 10] = call
        self.h10[h >> 12] = call

    def lookup(self, table, h):
        c = table.get(h)
        return f"<{c}>" if c else "<...>"


# ---------------------------------------------------------------- pakowanie (koder)

def _pack_basecall(call):
    c = call.upper()
    if c.startswith("3DA0") and len(c) <= 7:
        c = "3D0" + c[4:]
    elif c.startswith("3X") and len(c) > 2 and c[2].isalpha():
        c = "Q" + c[2:]
    if len(c) > 2 and c[2].isdigit() and len(c) <= 6:
        c6 = c.ljust(6)
    elif len(c) > 1 and c[1].isdigit() and len(c) <= 5:
        c6 = (" " + c).ljust(6)
    else:
        return None
    try:
        i0, i1, i2 = T_ANS.index(c6[0]), T_AN.index(c6[1]), T_NUM.index(c6[2])
        i3, i4, i5 = (T_LS.index(x) for x in c6[3:6])
    except ValueError:
        return None
    return ((((i0 * 36 + i1) * 10 + i2) * 27 + i3) * 27 + i4) * 27 + i5


def _pack28(tok):
    """Zwraca (n28, ip) albo None."""
    t = tok.upper()
    if t == "DE":
        return 0, 0
    if t == "QRZ":
        return 1, 0
    if t == "CQ":
        return 2, 0
    if t.startswith("CQ_") or t.startswith("CQ "):
        arg = t[3:]
        if arg.isdigit() and len(arg) == 3:
            return 3 + int(arg), 0
        if arg.isalpha() and 1 <= len(arg) <= 4:
            n = 0
            for ch in arg.rjust(4):
                n = n * 27 + T_LS.index(ch)
            return 1003 + n, 0
    ip = 0
    if t.endswith("/R") or t.endswith("/P"):
        ip, t = 1, t[:-2]
    n = _pack_basecall(t)
    if n is None:
        return None
    return NTOKENS + MAX22 + n, ip


def _pack_grid(extra):
    e = extra.upper().strip()
    if e == "":
        return MAXGRID4 + 1, 0
    if e == "RRR":
        return MAXGRID4 + 2, 0
    if e == "RR73":
        return MAXGRID4 + 3, 0
    if e == "73":
        return MAXGRID4 + 4, 0
    if len(e) == 4 and "A" <= e[0] <= "R" and "A" <= e[1] <= "R" and e[2:].isdigit():
        return (((ord(e[0]) - 65) * 18 + ord(e[1]) - 65) * 10 + int(e[2])) * 10 + int(e[3]), 0
    ir = 0
    if e.startswith("R") and len(e) > 1 and e[1] in "+-":
        ir, e = 1, e[1:]
    try:
        dd = int(e)
    except ValueError:
        return None
    dd = max(-30, min(32, dd))
    return MAXGRID4 + 35 + dd, ir


def pack_message(text):
    """Tekst -> 77-bitowa wiadomość (int). Obsługuje wiadomości standardowe i dowolny tekst."""
    words = text.upper().split()
    if len(words) >= 2 and words[0] == "CQ" and len(words) >= 3 and _pack28("CQ " + words[1]) and \
            _pack28(words[2]):
        words = ["CQ " + words[1]] + words[2:]
    if 2 <= len(words) <= 3:
        a, b = _pack28(words[0]), _pack28(words[1])
        g = _pack_grid(words[2] if len(words) == 3 else "")
        if a and b and g:
            i3 = 2 if words[0].endswith("/P") or words[1].endswith("/P") else 1
            n29a = (a[0] << 1) | a[1]
            n29b = (b[0] << 1) | b[1]
            return (((((n29a << 29) | n29b) << 1 | g[1]) << 15 | g[0]) << 3) | i3
    # dowolny tekst (do 13 znaków)
    t = text.upper()[:13].rjust(13)
    n = 0
    for ch in t:
        j = T_FULL.find(ch)
        n = n * 42 + (j if j >= 0 else 0)
    return (n << 6) | 0


def tones_for(payload77, proto):
    bits = int_to_bits(payload77, 77)
    if proto is FT4:
        bits = bits ^ _FT4_XOR
    crc = crc14(bits)
    cw = ldpc_encode(np.concatenate([bits, int_to_bits(crc, 14)]))
    nb = proto["bits"]
    data = [proto["gray"][bits_to_int(cw[i * nb:(i + 1) * nb])] for i in range(N_LDPC // nb)]
    tones = np.zeros(proto["nn"], np.int32)
    for p, t in proto["sync"]:
        tones[p] = t
    tones[proto["data"]] = data
    return tones


def synth(tones, proto, f0, fs=FS, amp=1.0):
    """GFSK jak w WSJT-X (BT=2 dla FT8, 1 dla FT4), z łagodnym narostem na końcach."""
    n = proto["sym"]
    spacing = fs / n
    bt = proto["bt"]
    t = (np.arange(3 * n) - 1.5 * n) / n
    c = np.pi * np.sqrt(2 / np.log(2)) * bt
    from math import erf
    pulse = np.array([0.5 * (erf(c * (x + 0.5)) - erf(c * (x - 0.5))) for x in t])
    dphi = np.zeros((len(tones) + 2) * n)
    for i, tn in enumerate(tones):
        dphi[i * n:i * n + 3 * n] += 2 * np.pi * spacing / fs * tn * pulse
    dphi[:2 * n] += 2 * np.pi * spacing / fs * tones[0] * pulse[n:]
    dphi[len(tones) * n:] += 2 * np.pi * spacing / fs * tones[-1] * pulse[:2 * n]
    dphi = dphi[n:n + len(tones) * n] + 2 * np.pi * f0 / fs
    phi = np.cumsum(dphi)
    x = amp * np.sin(phi)
    r = n // 8
    ramp = (1 - np.cos(np.linspace(0, np.pi, r))) / 2
    x[:r] *= ramp
    x[-r:] *= ramp[::-1]
    return x


# ---------------------------------------------------------------- rozpakowanie

def _unpack28(n28, ip, i3, hashes):
    if n28 < NTOKENS:
        if n28 == 0:
            return "DE"
        if n28 == 1:
            return "QRZ"
        if n28 == 2:
            return "CQ"
        if n28 <= 1002:
            return f"CQ {n28 - 3:03d}"
        if n28 <= 532443:
            n = n28 - 1003
            s = ""
            for _ in range(4):
                s = T_LS[n % 27] + s
                n //= 27
            return "CQ " + s.strip()
        return None
    n28 -= NTOKENS
    if n28 < MAX22:
        return hashes.lookup(hashes.h22, n28)
    n = n28 - MAX22
    c = [""] * 6
    c[5] = T_LS[n % 27]; n //= 27
    c[4] = T_LS[n % 27]; n //= 27
    c[3] = T_LS[n % 27]; n //= 27
    c[2] = T_NUM[n % 10]; n //= 10
    c[1] = T_AN[n % 36]; n //= 36
    if n >= 37:
        return None
    c[0] = T_ANS[n]
    s = "".join(c)
    if s.startswith("3D0") and s[3] != " ":
        call = "3DA0" + s[3:].strip()
    elif s[0] == "Q" and s[1].isalpha():
        call = "3X" + s[1:].strip()
    else:
        call = s.strip()
    if len(call) < 3 or " " in call:
        return None
    if ip:
        call += "/R" if i3 == 1 else "/P" if i3 == 2 else ""
    hashes.save(call)
    return call


def _unpack_grid(g, ir):
    if g <= MAXGRID4:
        n = g
        d3 = n % 10; n //= 10
        d2 = n % 10; n //= 10
        c1 = n % 18; n //= 18
        c0 = n % 18
        s = f"{chr(65 + c0)}{chr(65 + c1)}{d2}{d3}"
        return ("R " + s) if ir else s
    r = g - MAXGRID4
    if r == 1:
        return ""
    if r == 2:
        return "RRR"
    if r == 3:
        return "RR73"
    if r == 4:
        return "73"
    return ("R" if ir else "") + f"{r - 35:+03d}"


def _free_text(v71):
    s = ""
    for _ in range(13):
        s = T_FULL[v71 % 42] + s
        v71 //= 42
    return s.strip()


def unpack_message(p, hashes):
    """77-bitowa wiadomość (int) -> tekst albo None, gdy nie ma sensu."""
    i3 = p & 7
    n3 = (p >> 3) & 7
    if i3 in (1, 2):
        g = (p >> 3) & 0x7FFF
        ir = (p >> 18) & 1
        n29b = (p >> 19) & ((1 << 29) - 1)
        n29a = (p >> 48) & ((1 << 29) - 1)
        a = _unpack28(n29a >> 1, n29a & 1, i3, hashes)
        b = _unpack28(n29b >> 1, n29b & 1, i3, hashes)
        if a is None or b is None:
            return None
        return " ".join(x for x in (a, b, _unpack_grid(g, ir)) if x)
    if i3 == 4:
        icq = (p >> 3) & 1
        nrpt = (p >> 4) & 3
        iflip = (p >> 6) & 1
        n58 = (p >> 7) & ((1 << 58) - 1)
        n12 = p >> 65
        s = ""
        for _ in range(11):
            s = T_ANSS[n58 % 38] + s
            n58 //= 38
        call = s.strip()
        if len(call) < 3:
            return None
        hashes.save(call)
        other = hashes.lookup(hashes.h12, n12)
        c1, c2 = (call, other) if iflip else (other, call)
        if icq:
            return f"CQ {c2}"
        return " ".join(x for x in (c1, c2, ("", "RRR", "RR73", "73")[nrpt]) if x)
    if i3 == 0 and n3 == 0:
        t = _free_text(p >> 6)
        return t or None
    if i3 == 0 and n3 == 1:            # DXpedition: K1ABC RR73; W9XYZ <KH1/KH7Z> -08
        r5 = (p >> 6) & 31
        h10 = (p >> 11) & 1023
        c2 = (p >> 21) & ((1 << 28) - 1)
        c1 = (p >> 49) & ((1 << 28) - 1)
        a, b = _unpack28(c1, 0, 1, hashes), _unpack28(c2, 0, 1, hashes)
        if a is None or b is None:
            return None
        return f"{a} RR73; {b} {hashes.lookup(hashes.h10, h10)} {2 * r5 - 30:+03d}"
    if i3 == 0 and n3 == 5:
        return "TLM " + f"{p >> 6:018X}"
    return None


# ---------------------------------------------------------------- dekoder

def spectrogram(x, proto, osr_t=4, osr_f=2):
    """dB mocy: ramki co N/osr_t próbek, prążki co 1/osr_f odstępu tonów (okno prostokątne N, FFT osr_f·N)."""
    n = proto["sym"]
    hop = n // osr_t
    nfr = max(0, (len(x) - n) // hop + 1)
    if nfr == 0:
        return np.zeros((0, n + 1), np.float32)
    idx = np.arange(n)[None, :] + hop * np.arange(nfr)[:, None]
    fr = x[idx]
    spec = np.fft.rfft(fr, osr_f * n, axis=1)
    p = (spec.real ** 2 + spec.imag ** 2) / (n * n)
    return (10 * np.log10(p + 1e-14)).astype(np.float32)


class FTXDecoder:
    """Dekoduje jedno okno (slot) FT8 albo FT4 w paśmie f_lo..f_hi."""

    def __init__(self, proto, hashes=None):
        self.p = proto
        self.hashes = hashes or CallHash()
        self.osr_t = 4              # ramki co 1/4 symbolu
        self.osr_f = 2              # prążki co 1/2 odstępu tonów

    def decode(self, x, f_lo=150.0, f_hi=3200.0, max_cand=160, min_score=2.0, t_start=0.0,
               t_early=-1.5, t_late=3.2):
        """x: próbki od początku slotu (t_start = czas pierwszej próbki względem początku slotu).
        Zwraca listę słowników: snr, dt, freq, text, payload."""
        P = self.p
        n, osr = P["sym"], self.osr_t
        hop = n // osr
        x = np.asarray(x, np.float64)
        if len(x) < n * 10:
            return []
        x = x - x.mean()
        F = self.osr_f
        S = spectrogram(x, P, osr, F)
        df = FS / (F * n)                       # rozdzielczość prążka = pół odstępu tonów
        b_lo = max(1, int(f_lo / df))
        b_hi = min(S.shape[1] - F * P["tones"], int(f_hi / df))
        S = S[:, :b_hi + F * P["tones"]]
        noise = np.median(S, axis=0)
        # dopełnienie ramkami szumu, żeby objąć sygnały zaczynające się przed / kończące po oknie
        frame0_t = t_start                      # czas początku ramki 0 względem slotu
        pre = max(0, int(np.ceil((frame0_t - t_early) * FS / hop)))
        span = (P["nn"] - 1) * osr + 1
        last_start = int(np.ceil((t_late - frame0_t) * FS / hop)) + pre
        post = max(0, last_start + span - (S.shape[0] + pre))
        S = np.vstack([np.repeat(noise[None], pre, 0), S, np.repeat(noise[None], post, 0)])
        nJ = last_start + 1
        if nJ <= 0:
            return []
        B = np.arange(b_lo, b_hi)
        nB = len(B)
        score = np.zeros((nJ, nB), np.float32)
        cnt = 0
        T = P["tones"]
        blocks = {}
        for b, ln in P["sync_blocks"]:
            for i in range(ln):
                blocks[b + i] = (b, ln)
        for pos, tone in P["sync"]:
            j = pos * osr
            col = b_lo + F * tone
            sig = S[j:j + nJ, col:col + nB]
            terms = []
            if tone > 0:
                terms.append(S[j:j + nJ, col - F:col - F + nB])
            if tone < T - 1:
                terms.append(S[j:j + nJ, col + F:col + F + nB])
            b, ln = blocks[pos]
            if pos > b:
                terms.append(S[j - osr:j - osr + nJ, col:col + nB])
            if pos < b + ln - 1:
                terms.append(S[j + osr:j + osr + nJ, col:col + nB])
            for tm in terms:
                score += sig - tm
                cnt += 1
        score /= cnt
        # lokalne maksima
        pad = np.pad(score, 1, constant_values=-1e9)
        core = pad[1:-1, 1:-1]
        is_max = np.ones_like(core, bool)
        for dj in (-1, 0, 1):
            for db in (-1, 0, 1):
                if dj or db:
                    is_max &= core >= pad[1 + dj:1 + dj + nJ, 1 + db:1 + db + nB]
        cj, cb = np.nonzero(is_max & (core > min_score))
        if len(cj) == 0:
            return []
        order = np.argsort(-core[cj, cb])[:max_cand]
        cj, cb = cj[order], cb[order]
        # miękkie bity
        data_pos = np.array(P["data"])
        frames = cj[:, None] + data_pos[None, :] * osr                    # (C, ND)
        bins = (b_lo + cb)[:, None, None] + F * np.arange(T)[None, None, :]  # (C, 1, T)
        mag = S[frames[:, :, None], bins]                                  # (C, ND, T)
        g = np.array(P["gray"])
        s2 = mag[:, :, g]                                                  # s2[..., j] = moc tonu dla bitów j
        nb = P["bits"]
        llr = np.zeros((len(cj), len(data_pos), nb))
        idx = np.arange(T)
        for k in range(nb):
            mask = (idx >> (nb - 1 - k)) & 1
            llr[:, :, k] = s2[:, :, mask == 1].max(-1) - s2[:, :, mask == 0].max(-1)
        llr = llr.reshape(len(cj), -1)
        var = llr.var(axis=1, keepdims=True) + 1e-9
        llr = llr * np.sqrt(24.0 / var)
        bits, err = bp_decode(llr, 30)
        out, seen = [], set()
        # szum do SNR: mediana w czasie, potem mediana po ~470 Hz (żeby własne listki sygnału go nie zawyżały);
        # mediana mocy w dB leży 1,6 dB pod średnią — stąd / ln 2
        w = max(3, int(470 / df) | 1)
        padded = np.pad(noise, w // 2, mode="edge")
        smooth = np.median(np.lib.stride_tricks.sliding_window_view(padded, w), axis=1)
        lin_noise = 10 ** (smooth / 10) / np.log(2)
        for c in np.nonzero(err == 0)[0]:
            b91 = bits[c, :91]
            if not b91.any():
                continue
            msg = b91[:77].copy()
            if crc14(msg) != bits_to_int(b91[77:91]):
                continue
            if P is FT4:
                msg ^= _FT4_XOR
            payload = bits_to_int(msg)
            if payload in seen:
                continue
            text = unpack_message(payload, self.hashes)
            if not text:
                continue
            seen.add(payload)
            j0, b0 = cj[c], b_lo + cb[c]
            # SNR: moc tonów sygnału wobec szumu w paśmie 2500 Hz (jak w WSJT-X, w przybliżeniu)
            tones = tones_for(payload, P)
            fr = j0 + np.arange(P["nn"]) * osr
            ok = (fr >= pre) & (fr < S.shape[0] - post)
            ps = 10 ** (S[fr[ok], b0 + F * tones[ok]] / 10)
            pn = lin_noise[b0 + F * tones[ok]]
            ratio = max(np.mean(ps) / max(np.mean(pn), 1e-20) - 1, 1e-3)
            snr = 10 * np.log10(ratio) - 10 * np.log10(2500 / (FS / n))
            t0 = (j0 - pre) * hop / FS + frame0_t
            out.append(dict(snr=int(round(max(-30, min(40, snr)))), dt=round(t0 - 0.5, 1),
                            freq=int(round(b0 * df)), text=text, payload=payload))
        out.sort(key=lambda d: d["freq"])
        return out
