"""Publiczna lista odbiorników KiwiSDR pogrupowana według krajów.

Kraj ustalany jest z pozycji GPS odbiornika (granice z Natural Earth, plik countries.json),
bo pole „loc” jest wpisywane ręcznie i często nie zawiera kraju.
"""
import json
import math
import os
import re
import sys
import urllib.request

import config
import i18n
from i18n import tr

LIST_URL = "http://rx.linkfanel.net/kiwisdr_com.js"
CACHE = os.path.join(os.path.dirname(config.PATH), "sdr_cache.json")


def _resource(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


class Countries:
    def __init__(self):
        with open(_resource("countries.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.items = []
        idx = 1 if i18n.lang() == "en" else 0
        for names, rings in data:
            name = names[idx]
            for ring in rings:
                xs = [p[0] for p in ring]
                ys = [p[1] for p in ring]
                self.items.append((name, ring, (min(xs), min(ys), max(xs), max(ys))))

    @staticmethod
    def _inside(x, y, ring):
        inside = False
        j = len(ring) - 1
        for i in range(len(ring)):
            xi, yi = ring[i]
            xj, yj = ring[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                inside = not inside
            j = i
        return inside

    def find(self, lat, lon):
        for name, ring, (x0, y0, x1, y1) in self.items:
            if x0 <= lon <= x1 and y0 <= lat <= y1 and self._inside(lon, lat, ring):
                return name
        # wybrzeże / wyspy poza uproszczoną granicą: najbliższy punkt granicy do ~60 km
        best, bd = None, 0.6
        for name, ring, (x0, y0, x1, y1) in self.items:
            if x0 - bd <= lon <= x1 + bd and y0 - bd <= lat <= y1 + bd:
                for px, py in ring:
                    d = math.hypot((px - lon) * math.cos(math.radians(lat)), py - lat)
                    if d < bd:
                        best, bd = name, d
        return best or tr("Inne / nieznany")


def _parse(text):
    text = text[text.index("["):text.rindex("]") + 1]
    text = re.sub(r",\s*([\]}])", r"\1", text)
    return json.loads(text)


def _int(v, default=0):
    try:
        return int(str(v).strip())
    except ValueError:
        return default


def fetch():
    """Pobiera listę (albo bierze kopię z dysku, gdy brak internetu). Zwraca (lista, źródło)."""
    try:
        with urllib.request.urlopen(LIST_URL, timeout=20) as r:
            raw = _parse(r.read().decode("utf-8", "replace"))
        src = "internet"
        with open(CACHE, "w", encoding="utf-8") as f:
            json.dump(raw, f)
    except Exception:
        with open(CACHE, encoding="utf-8") as f:
            raw = json.load(f)
        src = "kopia lokalna (brak internetu)"
    countries = Countries()
    out = []
    for x in raw:
        if x.get("offline") == "yes" or x.get("status") not in (None, "active"):
            continue
        m = re.match(r"(https?)://([^:/]+)(?::(\d+))?", x.get("url", ""))
        if not m:
            continue
        scheme, host, port = m.group(1), m.group(2), m.group(3)
        if port:
            port = int(port)
        elif host.endswith("proxy.kiwisdr.com"):
            port = 8073  # proxy przekierowuje z 80 na 8073
        else:
            port = 443 if scheme == "https" else 80
        g = re.findall(r"[-\d.]+", x.get("gps", ""))
        lat, lon = (float(g[0]), float(g[1])) if len(g) >= 2 else (None, None)
        country = countries.find(lat, lon) if lat is not None and (lat, lon) != (0.0, 0.0) else tr("Inne / nieznany")
        bands = re.findall(r"\d+", x.get("bands", ""))
        top = int(bands[1]) / 1e6 if len(bands) >= 2 else 30.0
        snr = re.findall(r"\d+", x.get("snr", ""))
        out.append(dict(
            name=re.sub(r"<[^>]+>", "", x.get("name", "")).strip(), loc=x.get("loc", "").strip(),
            host=host, port=port, tls=scheme == "https", country=country, lat=lat, lon=lon,
            users=_int(x.get("users")), users_max=_int(x.get("users_max")),
            api=_int(x.get("ext_api"), -1), snr=int(snr[0]) if snr else None,
            top_mhz=top, antenna=x.get("antenna", "").strip(), grid=x.get("grid", "")))
    return out, src


def distance_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2 +
         math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 6371 * 2 * math.asin(math.sqrt(a))


def locator_to_latlon(loc):
    """Lokator Maidenhead (4 lub 6 znaków) -> środek pola."""
    loc = loc.strip().upper()
    if not re.fullmatch(r"[A-R]{2}\d{2}([A-X]{2})?", loc):
        return None
    lon = (ord(loc[0]) - 65) * 20 - 180 + int(loc[2]) * 2
    lat = (ord(loc[1]) - 65) * 10 - 90 + int(loc[3])
    if len(loc) == 6:
        lon += (ord(loc[4]) - 65) * 5 / 60 + 2.5 / 60
        lat += (ord(loc[5]) - 65) * 2.5 / 60 + 1.25 / 60
    else:
        lon += 1
        lat += 0.5
    return lat, lon
