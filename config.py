import json
import os

import sys

# Ustawienia leżą obok programu: przy exe obok pliku .exe, przy skrypcie obok main.py.
_BASE = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(_BASE, "config.json")

DEFAULTS = {
    "serial_port": "COM3",
    "baud": 9600,
    "cat_via": "serial",         # serial | omnirig
    "omnirig_rig": 1,            # RIG1 albo RIG2 w OmniRig
    "simulate": True,
    "poll_ms": 150,
    "tx_timeout_s": 180,
    "tx_meter": "PO",            # PO | ALC, zgodnie z menu 24 w radiu
    "wf_source": "kiwi",          # kiwi | sim  (później: rtlsdr)
    "kiwi_host": "",
    "kiwi_port": 8073,
    "kiwi_password": "",
    "kiwi_tls": False,
    "locator": "",
    "kiwi_zoom": 8,
    "rigctl_enabled": True,
    "dec_on": False,             # dekoder CW/RTTY/FT8/FT4 pod wodospadem
    "dec_mode": "AUTO",          # AUTO | CW | RTTY | FT8 | FT4
    "dec_source": "kiwi",        # kiwi | card | sim — skąd dźwięk
    "dec_device": "",            # nazwa wejścia karty dźwiękowej ("" = domyślne)
    "dec_rtty": "45.45/170",     # szybkość / przesuw RTTY
    "cw_pitch": 700,             # ton CW w radiu (dla karty dźwiękowej)
    "rigctl_port": 4532,
    "step_hz": 100,
    "wf_range": 50,
    "wf_offset": 0,
    "band_stack": {},
    "memories": [],
    "repeaters": [],
}


def load():
    cfg = dict(DEFAULTS)
    try:
        with open(PATH, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def save(cfg):
    tmp = PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    os.replace(tmp, PATH)
