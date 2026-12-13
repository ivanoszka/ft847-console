"""Import listy przemienników z CSV / Excela z automatycznym rozpoznaniem kolumn.

Przemiennik: dict(name, freq [Hz, częstotliwość wyjściowa = nasz RX], offset [Hz, ujemny = minus],
                  ctcss [Hz albo 0], qth, mode)
"""
import csv
import io
import re
import unicodedata

from i18n import tr


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


ALIASES = {
    "name": ["nazwa", "name", "znak", "call", "callsign", "przemiennik", "repeater", "ident"],
    "freq": ["czestotliwosc", "qrg", "freq", "frequency", "rx", "rxfreq", "wyjscie", "output", "out",
             "fout", "frx", "downlink", "czestotliwoscwyjsciowa"],
    "tx": ["tx", "txfreq", "wejscie", "input", "in", "fin", "ftx", "uplink", "czestotliwoscwejsciowa"],
    "offset": ["offset", "shift", "przesuniecie", "odstep", "odstepczestotliwosci"],
    "duplex": ["duplex", "kierunek", "dir"],
    "ctcss": ["ctcss", "ton", "tone", "pl", "subton", "rtonefreq", "ctcsstx", "tonetx", "ctcsshz"],
    "qth": ["qth", "lokalizacja", "miejsce", "miejscowosc", "location", "lokator", "locator", "city",
            "comment", "uwagi", "opis"],
    "mode": ["mode", "emisja", "tryb", "modulacja"],
}
_LOOKUP = {a: k for k, al in ALIASES.items() for a in al}


def _column(header):
    """Rozpoznaje nagłówek, np. „QRG [MHz]”, „Przesunięcie (kHz)”, „CTCSS Hz”."""
    h = re.sub(r"[\(\[].*?[\)\]]", "", str(header))
    n = re.sub(r"(mhz|khz|hz)$", "", _norm(h)) or _norm(h)
    if n in _LOOKUP:
        return _LOOKUP[n]
    for a, k in _LOOKUP.items():
        if len(a) >= 4 and n.startswith(a):
            return k
    return None


def _num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace("−", "-").replace(" ", "")
    s = re.sub(r"(?i)(mhz|khz|hz)$", "", s)
    if s.count(".") > 1:  # 145.637.50
        head, *rest = s.split(".")
        s = head + "." + "".join(rest)
    s = s.replace(",", ".")
    m = re.match(r"^[-+]?\d*\.?\d+", s)
    return float(m.group()) if m else None


def _freq_hz(v):
    x = _num(v)
    if x is None or x <= 0:
        return None
    if x < 1000:        # MHz
        return int(round(x * 1e6))
    if x < 1e6:         # kHz
        return int(round(x * 1e3))
    return int(round(x))


def _offset_hz(v):
    x = _num(v)
    if x is None:
        return None
    a = abs(x)
    if a < 50:
        hz = a * 1e6
    elif a < 50000:
        hz = a * 1e3
    else:
        hz = a
    return int(round(hz)) * (-1 if x < 0 else 1)


def _ctcss(v):
    if v is None or re.match(r"(?i)^\s*d\d", str(v)):  # DCS — pomijamy
        return 0.0
    x = _num(v)
    return x if x and 60 <= x <= 260 else 0.0


def _rows_csv(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "cp1250", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
    except csv.Error:
        dialect = csv.excel
        dialect.delimiter = ";" if sample.count(";") > sample.count(",") else ","
    return list(csv.reader(io.StringIO(text), dialect))


def _rows_xlsx(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    return [["" if c is None else c for c in r] for r in ws.iter_rows(values_only=True)]


def load(path):
    """Zwraca (lista_przemienników, raport_tekstowy)."""
    rows = _rows_xlsx(path) if path.lower().endswith((".xlsx", ".xlsm")) else _rows_csv(path)
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    # wiersz nagłówka = pierwszy z kolumną częstotliwości i co najmniej jedną inną rozpoznaną
    hdr_i, cand = None, {}
    for i, r in enumerate(rows[:20]):
        m = {}
        for j, c in enumerate(r):
            k = _column(c)
            if k:
                m.setdefault(k, []).append(j)
        if "freq" in m and len(m) >= 2:
            hdr_i, cand = i, m
            break
    if hdr_i is None:
        raise ValueError(tr("Nie znalazłem nagłówka z kolumną częstotliwości "
                            "(np. „Nazwa; Częstotliwość; Przesunięcie; CTCSS; QTH”)."))
    data = rows[hdr_i + 1:hdr_i + 51]

    def numeric(v):
        return isinstance(v, (int, float)) or re.fullmatch(r"\s*[-+]?[\d.,]+\s*(?i:mhz|khz|hz)?\s*", str(v)) is not None

    # gdy kilka kolumn pasuje (np. CHIRP: „Location” = numer kanału, „Tone” = tryb),
    # bierzemy pierwszą z sensownymi danymi: tekst dla nazwy/QTH, liczby dla reszty
    cols = {}
    for k, js in cand.items():
        def ok(j):
            vals = [r[j] for r in data if j < len(r) and str(r[j]).strip()]
            if not vals:
                return False
            if k in ("name", "qth", "mode", "duplex"):
                return k == "duplex" or any(not numeric(v) for v in vals)
            return any(numeric(v) for v in vals)
        cols[k] = next((j for j in js if ok(j)), js[0])
    # CHIRP: kolumna „Tone” mówi, czy ton jest używany (Tone/TSQL), a wartość jest w rToneFreq
    tone_mode = next((j for j in cand.get("ctcss", []) if j != cols.get("ctcss")
                      and any(str(r[j]).strip().lower() in ("tone", "tsql", "dtcs") for r in data if j < len(r))), None)

    def get(r, k):
        j = cols.get(k)
        return r[j] if j is not None and j < len(r) else None

    out, skipped = [], 0
    for r in rows[hdr_i + 1:]:
        f = _freq_hz(get(r, "freq"))
        if not f:
            skipped += 1
            continue
        off = 0
        tx = _freq_hz(get(r, "tx"))
        if tx:
            off = tx - f
        elif get(r, "offset") not in (None, ""):
            off = _offset_hz(get(r, "offset")) or 0
            if "duplex" in cols:  # styl CHIRP: kierunek osobno, w offsecie sama wartość
                d = str(get(r, "duplex") or "").strip().lower()
                if d == "-":
                    off = -abs(off)
                elif d == "+":
                    off = abs(off)
                elif d == "split":
                    t = _freq_hz(get(r, "offset"))
                    off = t - f if t else 0
                else:
                    off = 0
        mode = str(get(r, "mode") or "FM").strip().upper()
        mode = mode if mode in ("FM", "NFM", "AM", "USB", "LSB", "CW") else "FM"
        out.append(dict(
            name=str(get(r, "name") or "").strip() or f"{f / 1e6:.4f}",
            freq=f, offset=int(off), ctcss=(0.0 if tone_mode is not None and str(r[tone_mode] if tone_mode < len(r) else "").strip().lower()
                         not in ("tone", "tsql") else _ctcss(get(r, "ctcss"))),
            qth=str(get(r, "qth") or "").strip(),
            mode="FM-N" if mode == "NFM" else mode))
    found = ", ".join(k for k in ("name", "freq", "tx", "offset", "duplex", "ctcss", "qth", "mode") if k in cols)
    return out, tr("Wczytano {n} przemienników (pominięto {s} wierszy). Kolumny: {c}.", n=len(out), s=skipped, c=found)


TEMPLATE_EN = ("Name;Frequency;Offset;CTCSS;QTH\n"
               "SR9XXX;145.6750;-0.6;88.5;Example town\n"
               "SR9YYY;439.1250;-7.6;;Example 2\n")
TEMPLATE = ("Nazwa;Częstotliwość;Przesunięcie;CTCSS;QTH\n"
            "SR9XXX;145,6750;-0,6;88,5;Przykładowa miejscowość\n"
            "SR9YYY;439,1250;-7,6;;Przykład 2\n")
