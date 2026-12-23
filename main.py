"""FT-847 Console — panel sterowania Yaesu FT-847 z waterfallem z KiwiSDR."""
APP_NAME = "FT-847 Console"
VERSION = "0.1.4-alfa"
REPO_URL = "https://github.com/ivanoszka/ft847-console"
import logging
import math
import os
import sys
import traceback

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QAction, QColor, QFont, QFontMetrics, QIcon, QPixmap, QKeySequence, QLinearGradient, QPainter,
                           QPainterPath, QPen, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QFrame, QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSizePolicy,
                               QSpinBox, QSplitter, QTableWidget,
                               QTableWidgetItem, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

import config
import i18n
import repeaters
import sdrlist
from cat import MODE_TO_CODE, TUNE_SECONDS, RadioController, smeter_text
from kiwi import SimWaterfall, KiwiWaterfall
from decoder import MODES as DEC_MODES, DecoderEngine
from textmodes import RTTY_PRESETS
from rigctl import RigctlServer
from i18n import tr

BANDS = [  # nazwa, od, do, domyślna częstotliwość, mod
    ("160", 1_800_000, 2_000_000, 1_840_000, "LSB"),
    ("80", 3_500_000, 3_800_000, 3_700_000, "LSB"),
    ("40", 7_000_000, 7_200_000, 7_100_000, "LSB"),
    ("30", 10_100_000, 10_150_000, 10_120_000, "CW"),
    ("20", 14_000_000, 14_350_000, 14_200_000, "USB"),
    ("17", 18_068_000, 18_168_000, 18_120_000, "USB"),
    ("15", 21_000_000, 21_450_000, 21_200_000, "USB"),
    ("12", 24_890_000, 24_990_000, 24_940_000, "USB"),
    ("10", 28_000_000, 29_700_000, 28_500_000, "USB"),
    ("6", 50_000_000, 52_000_000, 50_150_000, "USB"),
    ("2", 144_000_000, 146_000_000, 144_300_000, "USB"),
    ("70", 430_000_000, 440_000_000, 432_200_000, "USB"),
]
MODE_BUTTONS = ["LSB", "USB", "CW", "CWR", "AM", "FM"]
STEPS = [10, 50, 100, 500, 1000, 2500, 5000, 10000, 12500, 25000]
ZOOMS = {"920 kHz": 5, "470 kHz": 6, "235 kHz": 7, "117 kHz": 8, "59 kHz": 9, "29 kHz": 10, "15 kHz": 11}
PASSBAND = {"USB": (300, 2700), "LSB": (-2700, -300), "CW": (-250, 250), "CWR": (-250, 250),
            "CW-N": (-125, 125), "CWR-N": (-125, 125), "AM": (-3000, 3000), "AM-N": (-2000, 2000),
            "FM": (-6000, 6000), "FM-N": (-3000, 3000)}

STYLE = """
QWidget { background: #10151c; color: #cfd8e3; font-family: Segoe UI; font-size: 10pt; }
QPushButton { background: #1b2430; border: 1px solid #2c3a4a; border-radius: 4px; padding: 5px 9px; }
QPushButton:hover { background: #243245; }
QPushButton:checked { background: #1f6fb2; color: white; border-color: #3d8fd6; }
QPushButton#ptt { font-size: 16pt; font-weight: bold; border-radius: 10px; border: 2px solid #3a4a5c;
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #26323f, stop:1 #161e28); }
QPushButton#ptt:hover { border-color: #5b7590; }
QPushButton#ptt:checked { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #e2493b, stop:1 #9d2218);
    border-color: #ff6b5c; color: white; }
QPushButton#tune { font-weight: bold; border-radius: 8px; border: 2px solid #3a4a5c; padding: 0; font-size: 9pt; }
QPushButton#tune:checked { background: #ff9f1a; color: #10151c; border-color: #ffc46b; }
QPushButton#msel { font-size: 9pt; font-weight: bold; padding: 0; }
QFrame#panel { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #1a222d, stop:1 #121820);
    border: 1px solid #263241; border-radius: 12px; }
QFrame#lcd { background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #05080b, stop:1 #0a1016);
    border: 1px solid #22303e; border-radius: 10px; }
QFrame#lcd QLabel { background: transparent; }
QLabel#dim { color: #4f6a80; font-size: 9pt; font-weight: bold; letter-spacing: 1px; }
QLabel#sql { font-size: 9pt; font-weight: bold; padding: 2px 8px; border-radius: 4px;
    color: #4f6a80; border: 1px solid #22303e; }
QComboBox, QSpinBox, QLineEdit, QListWidget { background: #161e28; border: 1px solid #2c3a4a; padding: 3px; }
QComboBox:disabled, QSpinBox:disabled, QLineEdit:disabled { color: #4f6a80; }
QLabel#mode { font-size: 11pt; font-weight: bold; color: #7fd1ff; padding: 2px 10px;
    border: 1px solid #2a5d80; border-radius: 4px; }
QLabel#tx { font-size: 11pt; font-weight: bold; padding: 2px 12px; border-radius: 4px; }
QTabWidget::pane { border: 1px solid #263241; border-radius: 6px; top: -1px; }
QTabBar::tab { background: #161e28; border: 1px solid #263241; padding: 6px 14px; margin-right: 2px;
    border-top-left-radius: 6px; border-top-right-radius: 6px; color: #8fa3b8; }
QTabBar::tab:selected { background: #1f6fb2; color: white; border-color: #3d8fd6; }
QTableWidget { background: #121820; alternate-background-color: #161e28; border: 1px solid #263241;
    selection-background-color: #1f6fb2; selection-color: white; outline: 0; }
QTreeWidget { background: #121820; alternate-background-color: #161e28; border: 1px solid #263241;
    selection-background-color: #1f6fb2; selection-color: white; outline: 0; }
QHeaderView::section { background: #1b2430; color: #8fa3b8; border: none; padding: 4px 6px; font-weight: bold; }
QFrame#lcd QLabel#alfa, QLabel#alfa { color: #10151c; background: #ff9f1a; font-size: 8pt; font-weight: bold;
    padding: 1px 6px; border-radius: 3px; letter-spacing: 1px; }
QStatusBar QLabel { color: #8fa3b8; padding: 0 8px; }
QFrame#dec { background: #0c1117; border: 1px solid #263241; border-radius: 8px; }
QFrame#dec QLabel { background: transparent; }
QPlainTextEdit#dectext { background: #070a0e; color: #d6e6d8; border: 1px solid #1d2733; border-radius: 4px;
    font-family: Consolas; font-size: 10pt; selection-background-color: #1f6fb2; }
QPushButton#decon { font-weight: bold; padding: 4px 10px; }
QPushButton#decon:checked { background: #1e7a46; border-color: #39b56e; color: white; }
QPushButton#dmode { font-size: 9pt; font-weight: bold; padding: 3px 8px; min-width: 38px; }
QLabel#decstat { color: #8fd3a8; font-weight: bold; }
QSplitter::handle { background: #10151c; }
"""


def fmt_freq(hz):
    return f"{hz // 1_000_000}.{(hz // 1000) % 1000:03d}.{(hz % 1000) // 10:02d}"


def band_of(hz):
    for b in BANDS:
        if b[1] <= hz <= b[2]:
            return b[0]
    return None


def make_icon():
    """Ikona: wskazówka miernika na bursztynowej tarczy."""
    pm = QPixmap(256, 256)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#10151c"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(8, 8, 240, 240, 48, 48)
    g = QLinearGradient(0, 40, 0, 200)
    g.setColorAt(0, QColor("#f6e3a8"))
    g.setColorAt(1, QColor("#d9a94e"))
    p.setBrush(g)
    p.drawRoundedRect(30, 46, 196, 140, 18, 18)
    p.setPen(QPen(QColor("#1a1a1a"), 9))
    p.drawArc(QRectF(48, 78, 160, 160), 40 * 16, 60 * 16)
    p.setPen(QPen(QColor("#c0221b"), 9))
    p.drawArc(QRectF(48, 78, 160, 160), 30 * 16, 10 * 16)
    p.setPen(QPen(QColor("#b0170f"), 8, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(128, 178, 172, 84)
    p.setPen(QColor("#5fd3ff"))
    p.setFont(QFont("Consolas", 34, QFont.Bold))
    p.drawText(QRectF(8, 186, 240, 60), Qt.AlignCenter, "847")
    p.end()
    return QIcon(pm)


class Bridge(QObject):
    radio = Signal(dict)
    row = Signal(object, float, float)
    wf_status = Signal(str)
    rig_status = Signal(str)
    dec_text = Signal(str)
    dec_ft = Signal(object, str, float)
    dec_status = Signal(dict)
    dec_marks = Signal(object)


class FreqDisplay(QWidget):
    tune = Signal(int)
    PLACES = [100_000_000, 10_000_000, 1_000_000, None, 100_000, 10_000, 1_000, None, 100, 10]

    def __init__(self):
        super().__init__()
        self.freq, self.tx = 0, False
        self.fnt = QFont("Consolas", 50, QFont.Bold)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip(tr("Kółko myszy nad cyfrą stroi tę cyfrę · dwuklik: wpisz częstotliwość"))

    def text(self):
        f = self.freq
        return f"{f // 1_000_000:3d}.{(f // 1000) % 1000:03d}.{(f % 1000) // 10:02d}"

    def sizeHint(self):
        fm = QFontMetrics(self.fnt)
        return QSize(fm.horizontalAdvance("000.000.00") + 24, fm.height() + 4)

    def _cells(self):
        fm = QFontMetrics(self.fnt)
        x, out = self.width() - fm.horizontalAdvance(self.text()) - 8, []
        for ch in self.text():
            w = fm.horizontalAdvance(ch)
            out.append((x, w, ch))
            x += w
        return out

    def set(self, freq, tx):
        if (freq, tx) != (self.freq, self.tx):
            self.freq, self.tx = freq, tx
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setFont(self.fnt)
        fm = QFontMetrics(self.fnt)
        y = (self.height() + fm.ascent() - fm.descent()) // 2
        col = QColor("#ff5a4a") if self.tx else QColor("#5fd3ff")
        ghost = QColor("#0a141b") if not self.tx else QColor("#1a0d0d")
        for x, _w, ch in self._cells():
            p.setPen(ghost)
            p.drawText(x, y, "8" if ch != "." else ".")
            if ch != " ":
                p.setPen(col)
                p.drawText(x, y, ch)

    def wheelEvent(self, e):
        x = e.position().x()
        for i, (cx, w, _ch) in enumerate(self._cells()):
            if cx <= x < cx + w and self.PLACES[i]:
                d = 1 if e.angleDelta().y() > 0 else -1
                self.tune.emit(max(10, self.freq + d * self.PLACES[i]))
                break
        e.accept()

    def mouseDoubleClickEvent(self, _):
        v, ok = QInputDialog.getDouble(self, tr("Częstotliwość"), "MHz:", self.freq / 1e6, 0.1, 500.0, 5)
        if ok:
            self.tune.emit(int(round(v * 1e5)) * 10)


class AnalogMeter(QWidget):
    """Wskazówkowy miernik jak w radiu: skala S przy odbiorze, PO przy nadawaniu."""
    SPAN = 46  # wychylenie wskazówki w stopniach od pionu
    UNITS = {"PO": "W", "ALC": "%"}  # pełna skala: 100 W / 100 %

    def __init__(self):
        super().__init__()
        self.setMinimumSize(300, 150)
        self.target = self.value = 0.0  # 0..1
        self.tx, self.text = False, ""
        self.kind = "PO"  # co radio podaje przy nadawaniu: PO albo ALC
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(30)

    @staticmethod
    def s_pos(db):  # dB względem S9 -> 0..1 (S0..S9 = 60% skali)
        return max(0.0, (db + 54) / 54 * 0.6) if db <= 0 else min(1.0, 0.6 + db / 60 * 0.4)

    def set_rx(self, raw, connected):
        self.tx = False
        self.target = self.s_pos(-54 + raw * 114 / 31) if connected else 0.0
        self.text = smeter_text(raw) if connected else ""

    def set_tx(self, raw):
        self.tx = True
        self.target = raw / 31
        self.raw = raw
        self.text = f"{self.kind} {raw * 100 / 31:.0f} {self.UNITS[self.kind]}"

    def set_kind(self, kind):
        self.kind = kind
        if self.tx:
            self.set_tx(self.raw)
        self.update()

    def _tick(self):
        k = 0.45 if self.target > self.value else 0.12  # szybki atak, wolny powrót
        nv = self.value + (self.target - self.value) * k
        if abs(nv - self.value) > 1e-4:
            self.value = nv
            self.update()

    def _pt(self, cx, cy, r, pos):
        a = math.radians((pos * 2 - 1) * self.SPAN)
        return QPointF(cx + r * math.sin(a), cy - r * math.cos(a))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        face = QRectF(2, 2, w - 4, h - 4)
        g = QLinearGradient(0, 0, 0, h)
        g.setColorAt(0, QColor("#f6e3a8"))
        g.setColorAt(1, QColor("#d9a94e"))
        p.setPen(QPen(QColor("#2c3a4a"), 2))
        p.setBrush(g)
        p.drawRoundedRect(face, 8, 8)
        cx, cy = w / 2, h * 1.12
        r1, r2 = h * 0.92, h * 0.70
        black, red = QColor("#1a1a1a"), QColor("#c0221b")
        # łuk S
        p.setBrush(Qt.NoBrush)
        for start, end, col in ((0, 0.6, black), (0.6, 1.0, red)):
            p.setPen(QPen(col, 2.5))
            path = QPainterPath(self._pt(cx, cy, r1, start))
            for i in range(1, 41):
                path.lineTo(self._pt(cx, cy, r1, start + (end - start) * i / 40))
            p.drawPath(path)
        f = QFont("Segoe UI", max(7, int(h / 16)), QFont.Bold)
        p.setFont(f)
        fm = QFontMetrics(f)

        def label(pos, r, txt, col):
            pt = self._pt(cx, cy, r, pos)
            p.setPen(col)
            p.drawText(QPointF(pt.x() - fm.horizontalAdvance(txt) / 2, pt.y()), txt)

        for n in range(1, 10):
            pos = n / 9 * 0.6
            long_ = n % 2 == 1
            p.setPen(QPen(black, 2 if long_ else 1.2))
            p.drawLine(self._pt(cx, cy, r1, pos), self._pt(cx, cy, r1 + (9 if long_ else 5), pos))
            if long_:
                label(pos, r1 + 12, str(n), black)
        for db in (10, 20, 30, 40, 50, 60):
            pos = self.s_pos(db)
            major = db % 20 == 0
            p.setPen(QPen(red, 2 if major else 1.2))
            p.drawLine(self._pt(cx, cy, r1, pos), self._pt(cx, cy, r1 + (9 if major else 5), pos))
            if major:
                label(pos, r1 + 12, f"+{db}", red)
        # łuk PO / ALC (0..100 W albo 0..100 %)
        p.setPen(QPen(black, 1.6))
        path = QPainterPath(self._pt(cx, cy, r2, 0))
        for i in range(1, 41):
            path.lineTo(self._pt(cx, cy, r2, i / 40))
        p.drawPath(path)
        f2 = QFont("Segoe UI", max(6, int(h / 20)))
        p.setFont(f2)
        fm = QFontMetrics(f2)
        for n in range(0, 101, 20):
            pos = n / 100
            p.setPen(QPen(black, 1.4))
            p.drawLine(self._pt(cx, cy, r2, pos), self._pt(cx, cy, r2 - 6, pos))
            label(pos, r2 - 8 - fm.ascent(), str(n), black)
        # opisy
        p.setFont(QFont("Segoe UI", max(7, int(h / 15)), QFont.Bold))
        p.setPen(black if not self.tx else QColor("#7a5a20"))
        p.drawText(QPointF(14, h * 0.30), "S")
        p.setPen(black if self.tx else QColor("#7a5a20"))
        p.drawText(QPointF(14, h * 0.62), f"{self.kind} {self.UNITS[self.kind]}")
        p.setPen(QColor("#3a2a10"))
        p.setFont(QFont("Consolas", max(7, int(h / 16)), QFont.Bold))
        p.drawText(QRectF(0, h * 0.70, w - 12, h * 0.2), Qt.AlignRight | Qt.AlignVCenter, self.text)
        # wskazówka
        p.setClipRect(face.adjusted(3, 3, -3, -3))
        tip = self._pt(cx, cy, r1 + 10, self.value)
        p.setPen(QPen(QColor(0, 0, 0, 60), 3))
        p.drawLine(QPointF(cx + 2, cy), tip + QPointF(2, 1))
        p.setPen(QPen(QColor("#b0170f"), 2))
        p.drawLine(QPointF(cx, cy), tip)
        # osłona osi wskazówki
        p.setClipping(False)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#1b2430"))
        p.drawRoundedRect(QRectF(w * 0.30, h - h * 0.13, w * 0.40, h * 0.13 + 2), 6, 6)


class SortItem(QTableWidgetItem):
    """Komórka tabeli sortowana po wartości (liczbowo), a nie po tekście."""

    def __init__(self, text, key):
        super().__init__(text)
        self.key = key

    def __lt__(self, other):
        try:
            return self.key < other.key
        except TypeError:
            return str(self.key) < str(other.key)


class FreqAxis(pg.AxisItem):
    def tickStrings(self, values, scale, spacing):
        d = 3 if spacing >= 1000 else 4 if spacing >= 100 else 5
        return [f"{v / 1e6:.{d}f}" for v in values]


class Panadapter(QWidget):
    clicked = Signal(float)
    wheel = Signal(int)
    ROWS, BINS = 300, 1024

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        pg.setConfigOptions(imageAxisOrder="row-major", antialias=False)
        self.glw = pg.GraphicsLayoutWidget()
        self.glw.setBackground("#070a0e")
        self.sp = self.glw.addPlot(row=0, col=0, axisItems={"bottom": FreqAxis("bottom")})
        self.wp = self.glw.addPlot(row=1, col=0)
        self.glw.ci.layout.setRowStretchFactor(0, 2)
        self.glw.ci.layout.setRowStretchFactor(1, 5)
        for pl in (self.sp, self.wp):
            pl.setMouseEnabled(False, False)
            pl.hideButtons()
            pl.setMenuEnabled(False)
        self.sp.showGrid(x=True, y=True, alpha=0.15)
        self.wp.setXLink(self.sp)
        self.wp.hideAxis("left")
        self.wp.hideAxis("bottom")
        self.wp.invertY(True)
        self.wp.setYRange(0, self.ROWS, padding=0)
        self.sp.getAxis("left").setWidth(40)
        self.wp.getAxis("left").setWidth(40)
        self.wp.showAxis("left")
        self.wp.getAxis("left").setStyle(showValues=False)
        self.curve = self.sp.plot(pen=pg.mkPen("#7fd1ff", width=1), fillLevel=-200,
                                  brush=pg.mkBrush(40, 120, 200, 60))
        self.img = pg.ImageItem()
        self.wp.addItem(self.img)
        cmap = pg.ColorMap([0, 0.25, 0.5, 0.7, 0.85, 1.0],
                           [(0, 0, 0), (0, 0, 120), (0, 110, 255), (0, 230, 200), (255, 230, 0), (255, 40, 0)])
        self.img.setLookupTable(cmap.getLookupTable(nPts=256))
        self.marks, self.regions = [], []
        for pl in (self.sp, self.wp):
            reg = pg.LinearRegionItem(movable=False, brush=pg.mkBrush(255, 255, 255, 28), pen=pg.mkPen(None))
            line = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen("#ff5a4a", width=1))
            pl.addItem(reg)
            pl.addItem(line)
            self.regions.append(reg)
            self.marks.append(line)
        self.dec_lines = []
        for pl in (self.sp, self.wp):
            for _ in range(2):
                ln = pg.InfiniteLine(angle=90, movable=False, pen=pg.mkPen("#5fe08a", width=1, style=Qt.DashLine))
                ln.hide()
                pl.addItem(ln)
                self.dec_lines.append(ln)
        self.info = QLabel("Brak danych waterfalla")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.glw)
        self.glw.scene().sigMouseClicked.connect(self._on_click)
        self.glw.viewport().installEventFilter(self)

        self.view_center, self.span = 0.0, 0.0
        self.buf = np.full((self.ROWS, self.BINS), -140, np.float32)
        self.avg = None
        self.floor = -120.0

    # --- geometria ---
    @property
    def binw(self):
        return self.span / self.BINS

    def view_start(self):
        return self.view_center - self.span / 2

    def set_radio(self, freq, mode):
        lo, hi = PASSBAND.get(mode, (-1500, 1500))
        for line, reg in zip(self.marks, self.regions):
            line.setValue(freq)
            reg.setRegion((freq + lo, freq + hi))
        if self.span <= 0:
            self.view_center = freq
            return
        shift = int(round((freq - self.view_center) / self.binw))
        if shift:
            if abs(shift) >= self.BINS:
                self.buf.fill(self.floor)
                self.avg = None
            else:
                self.buf = np.roll(self.buf, -shift, axis=1)
                if shift > 0:
                    self.buf[:, -shift:] = self.floor
                else:
                    self.buf[:, :-shift] = self.floor
                if self.avg is not None:
                    self.avg = None
            self.view_center += shift * self.binw
            self._redraw(curve=False)
            self.sp.setXRange(self.view_start(), self.view_start() + self.span, padding=0)

    def set_dec_marks(self, freqs):
        """Zielone kreski: częstotliwości, na których siedzi dekoder (ton CW, tony RTTY)."""
        freqs = list(freqs)[:2]
        for i, ln in enumerate(self.dec_lines):
            k = i % 2
            if k < len(freqs):
                ln.setValue(freqs[k])
                ln.show()
            else:
                ln.hide()

    def add_row(self, db, start, span_row):
        if abs(span_row - self.span) > 1:
            self.span = span_row
            self.buf.fill(self.floor)
            self.avg = None
            self.sp.setXRange(self.view_start(), self.view_start() + self.span, padding=0)
        grid = self.view_start() + (np.arange(self.BINS) + 0.5) * self.binw
        src = start + (np.arange(db.size) + 0.5) * span_row / db.size
        row = np.interp(grid, src, db, left=np.nan, right=np.nan)
        noise = float(np.nanpercentile(row, 30)) if np.isfinite(row).any() else self.floor
        self.floor = 0.95 * self.floor + 0.05 * noise
        row = np.where(np.isfinite(row), row, self.floor).astype(np.float32)
        self.buf[1:] = self.buf[:-1]
        self.buf[0] = row
        self.avg = row if self.avg is None else 0.6 * self.avg + 0.4 * row
        self._redraw(curve=True, grid=grid)

    def _redraw(self, curve, grid=None):
        lo = self.floor - 5 + self.cfg["wf_offset"]
        hi = lo + self.cfg["wf_range"]
        self.img.setImage(self.buf, autoLevels=False, levels=(lo, hi))
        self.img.setRect(QRectF(self.view_start(), 0, self.span, self.ROWS))
        if curve and self.avg is not None:
            self.curve.setData(grid, self.avg)
            base = 5 * round(self.floor / 5)
            self.curve.setFillLevel(base - 20)
            self.sp.setYRange(base - 15, base + self.cfg["wf_range"] + 15, padding=0)

    # --- mysz ---
    def _on_click(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        pos = ev.scenePos()
        for pl in (self.sp, self.wp):
            if pl.vb.sceneBoundingRect().contains(pos):
                self.clicked.emit(pl.vb.mapSceneToView(pos).x())
                return

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Wheel:
            self.wheel.emit(1 if ev.angleDelta().y() > 0 else -1)
            return True
        return False


class DecoderPanel(QFrame):
    """Pasek dekodera pod wodospadem: włącznik, wybór emisji, stan, CZYŚĆ i okno tekstu."""
    power = Signal(bool)
    mode_changed = Signal(str)
    rtty_changed = Signal(float, int)

    def __init__(self, cfg):
        super().__init__()
        self.setObjectName("dec")
        self.cfg = cfg
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 6, 8, 8)
        v.setSpacing(6)
        h = QHBoxLayout()
        h.setSpacing(6)
        self.on = QPushButton(tr("DEKODER"))
        self.on.setObjectName("decon")
        self.on.setCheckable(True)
        self.on.setChecked(cfg.get("dec_on", False))
        self.on.setToolTip(tr("Włącza dekoder. Dźwięk bierze z KiwiSDR albo z karty dźwiękowej "
                              "(Konsola → Ustawienia → Dekoder)."))
        self.on.toggled.connect(self.power.emit)
        h.addWidget(self.on)
        h.addSpacing(6)
        self.mode_btns = {}
        for mname in DEC_MODES:
            b = QPushButton(mname)
            b.setObjectName("dmode")
            b.setCheckable(True)
            b.clicked.connect(lambda _=False, x=mname: self._pick_mode(x))
            h.addWidget(b)
            self.mode_btns[mname] = b
        self.mode_btns["AUTO"].setToolTip(tr("Sam rozpoznaje: FT8/FT4 po częstotliwości, a RTTY i CW po widmie "
                                             "(w modzie CW radia, gdy nie ma pary tonów RTTY, zakłada CW)."))
        self.rtty = QComboBox()
        for baud, shift in RTTY_PRESETS:
            self.rtty.addItem(f"RTTY {baud:g} Bd / {shift} Hz", f"{baud:g}/{shift}")
        self.rtty.setCurrentIndex(max(0, self.rtty.findData(cfg.get("dec_rtty", "45.45/170"))))
        self.rtty.setToolTip(tr("Szybkość i przesuw RTTY. Krótkofalowcy: 45,45 Bd / 170 Hz; DWD (pogoda): 50 Bd / 450 Hz."))
        self.rtty.currentIndexChanged.connect(self._rtty)
        h.addWidget(self.rtty)
        h.addSpacing(8)
        self.stat = QLabel("")
        self.stat.setObjectName("decstat")
        h.addWidget(self.stat, 1)
        self.clear = QPushButton(tr("CZYŚĆ"))
        self.clear.setToolTip(tr("Czyści okno dekodera"))
        h.addWidget(self.clear)
        v.addLayout(h)
        self.text = QPlainTextEdit()
        self.text.setObjectName("dectext")
        self.text.setReadOnly(True)
        self.text.setMaximumBlockCount(3000)
        self.text.setPlaceholderText(tr("Zaznacz transmisję na wodospadzie (kliknij ją) i włącz DEKODER. "
                                        "FT8/FT4 dekoduje całe podpasmo co 15 / 7,5 s — zegar PC musi być dokładny."))
        v.addWidget(self.text, 1)
        self.clear.clicked.connect(self.text.clear)
        self._pick_mode(cfg.get("dec_mode", "AUTO"), emit=False)

    def _pick_mode(self, m, emit=True):
        for k, b in self.mode_btns.items():
            b.setChecked(k == m)
        self.cfg["dec_mode"] = m
        if emit:
            self.mode_changed.emit(m)

    def _rtty(self):
        data = self.rtty.currentData()
        self.cfg["dec_rtty"] = data
        b, s = data.split("/")
        self.rtty_changed.emit(float(b), int(s))

    def _at_bottom(self):
        sb = self.text.verticalScrollBar()
        return sb.value() >= sb.maximum() - 4

    def _scroll(self, follow):
        if follow:
            self.text.verticalScrollBar().setValue(self.text.verticalScrollBar().maximum())

    def add_text(self, s):
        follow = self._at_bottom()
        c = self.text.textCursor()
        c.movePosition(c.MoveOperation.End)
        c.insertText(s)
        self._scroll(follow)

    def add_ft(self, res, mode, s0):
        import html
        import time as _t
        follow = self._at_bottom()
        if self.text.toPlainText() and not self.text.toPlainText().endswith("\n"):
            self.add_text("\n")
        hhmmss = _t.strftime("%H%M%S", _t.gmtime(s0))
        if not res:
            self.text.appendHtml(f'<span style="color:#3d5266">{hhmmss} {mode} —</span>')
        for r in res:
            line = f"{hhmmss} {r['snr']:+4d} {r['dt']:+4.1f} {r['freq']:5d} ~ {r['text']}"
            line = html.escape(line).replace(" ", "&nbsp;")
            if r.get("here"):
                color, wt = "#ffd24a", "bold"
            elif r["text"].startswith("CQ"):
                color, wt = "#5fe08a", "normal"
            else:
                color, wt = "#d6e6d8", "normal"
            self.text.appendHtml(f'<span style="color:{color};font-weight:{wt}">{line}</span>')
        self.add_text("")
        self._scroll(follow)

    def set_status(self, st):
        r = st.get("rtty")
        if r and st.get("auto") and r != self.rtty.currentData() and self.rtty.findData(r) >= 0:
            self.rtty.blockSignals(True)            # AUTO dobrał przesuw sam — pokaż to na liście
            self.rtty.setCurrentIndex(self.rtty.findData(r))
            self.rtty.blockSignals(False)
            self.cfg["dec_rtty"] = r
        if not self.on.isChecked():
            self.stat.setText("")
            return
        mode = st.get("mode")
        if mode is None:
            txt = tr("AUTO: szukam sygnału…") if st.get("auto") else ""
        else:
            txt = (f"AUTO → {mode}" if st.get("auto") else mode) + (f"  ·  {st['detail']}" if st.get("detail") else "")
        dot = "●" if st.get("sig") else "○"
        self.stat.setText(f"{dot} {txt}")


class SdrPicker(QDialog):
    """Wybór publicznego odbiornika KiwiSDR, pogrupowanego według krajów."""
    loaded = Signal(object, str)

    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.cfg, self.chosen, self.rows = cfg, None, []
        self.setWindowTitle(tr("Odbiorniki SDR (KiwiSDR) według krajów"))
        self.resize(980, 640)
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.q = QLineEdit()
        self.q.setPlaceholderText(tr("Szukaj: kraj, miejscowość, znak, antena…"))
        self.q.setClearButtonEnabled(True)
        self.q.textChanged.connect(self._fill)
        self.only_api = QCheckBox(tr("Tylko wpuszczające programy"))
        self.only_api.setChecked(True)
        self.only_api.setToolTip(tr("Część odbiorników wpuszcza tylko przeglądarkę — z konsoli nie zadziałają."))
        self.only_free = QCheckBox(tr("Tylko z wolnym miejscem"))
        self.only_free.setChecked(True)
        for w in (self.only_api, self.only_free):
            w.toggled.connect(self._fill)
        top.addWidget(self.q, 1)
        top.addWidget(self.only_api)
        top.addWidget(self.only_free)
        v.addLayout(top)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr(x) for x in ("Kraj / odbiornik", "Miejscowość", "Użytk.", "Programy", "SNR",
                                                   "Odległość", "Antena")])
        self.tree.setAlternatingRowColors(True)
        self.tree.setSortingEnabled(False)
        self.tree.setColumnWidth(0, 300)
        self.tree.setColumnWidth(1, 190)
        for c in (2, 3, 4, 5):
            self.tree.setColumnWidth(c, 72)
        self.tree.itemDoubleClicked.connect(lambda it, _c: self._use(it))
        v.addWidget(self.tree, 1)
        self.info = QLabel(tr("Pobieram listę odbiorników…"))
        self.info.setObjectName("dim")
        v.addWidget(self.info)
        bb = QDialogButtonBox()
        self.ok = bb.addButton(tr("Użyj tego odbiornika"), QDialogButtonBox.AcceptRole)
        bb.addButton(tr("Anuluj"), QDialogButtonBox.RejectRole)
        bb.accepted.connect(lambda: self._use(self.tree.currentItem()))
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.home = sdrlist.locator_to_latlon(cfg.get("locator", ""))
        self.loaded.connect(self._loaded)
        import threading
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        try:
            rows, src = sdrlist.fetch()
        except Exception as e:
            rows, src = [], tr("błąd: {e}", e=e)
        self.loaded.emit(rows, src)

    def _loaded(self, rows, src):
        self.rows = rows
        if self.home:
            for r in rows:
                r["km"] = (sdrlist.distance_km(self.home[0], self.home[1], r["lat"], r["lon"])
                           if r["lat"] is not None else None)
        self.src = src
        if self.home:  # kraj użytkownika (z lokatora) na górze listy
            try:
                self.mine = sdrlist.Countries().find(*self.home)
            except Exception:
                pass
        self._fill()

    def _fill(self):
        q = self.q.text().strip().lower()
        groups = {}
        for r in self.rows:
            if self.only_api.isChecked() and r["api"] == 0:
                continue
            if self.only_free.isChecked() and r["users_max"] and r["users"] >= r["users_max"]:
                continue
            if q and q not in " ".join((r["country"], r["name"], r["loc"], r["host"], r["antenna"])).lower():
                continue
            groups.setdefault(r["country"], []).append(r)
        self.tree.clear()
        mine = getattr(self, "mine", None) or tr("Polska")
        order = sorted(groups, key=lambda c: (c != mine, c == tr("Inne / nieznany"), c))
        shown = 0
        for c in order:
            rs = sorted(groups[c], key=lambda r: (r.get("km") if r.get("km") is not None else 1e9, r["name"]))
            top = QTreeWidgetItem([f"{c}  ({len(rs)})"])
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            self.tree.addTopLevelItem(top)
            for r in rs:
                api = "?" if r["api"] < 0 else (tr("nie") if r["api"] == 0 else str(r["api"]))
                km = f"{r['km']:.0f} km" if r.get("km") is not None else ""
                it = QTreeWidgetItem([r["name"] or r["host"], r["loc"], f"{r['users']}/{r['users_max']}", api,
                                      str(r["snr"] or ""), km, r["antenna"]])
                it.setData(0, Qt.UserRole, r)
                it.setToolTip(0, f"{r['host']}:{r['port']}")
                if r["host"].endswith("proxy.kiwisdr.com"):
                    for col in range(7):
                        it.setForeground(col, QColor("#6b7f93"))
                    it.setToolTip(0, tr("{host} — przez serwer pośredniczący kiwisdr.com, bywa niedostępny", host=r["host"]))
                it.setToolTip(6, r["antenna"])
                top.addChild(it)
                shown += 1
            top.setExpanded(c == mine or bool(q) or len(order) <= 3)
        self.info.setText(tr("{shown} odbiorników w {n} krajach · lista: {src}", shown=shown, n=len(order),
                             src=tr(getattr(self, "src", "…")))
                          + ("" if self.home else tr(" · podaj swój lokator w Ustawieniach, żeby widzieć odległość")))

    def _use(self, it):
        r = it.data(0, Qt.UserRole) if it else None
        if r:
            self.chosen = r
            self.accept()


class SettingsDialog(QDialog):
    def __init__(self, cfg, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Ustawienia"))
        self.cfg = cfg
        f = QFormLayout(self)
        import serial.tools.list_ports
        self.port = QComboBox()
        self.port.setEditable(True)
        self.port.addItems([p.device for p in serial.tools.list_ports.comports()])
        self.port.setCurrentText(cfg["serial_port"])
        self.baud = QComboBox()
        self.baud.addItems(["4800", "9600", "57600"])
        self.baud.setCurrentText(str(cfg["baud"]))
        self.via = QComboBox()
        self.via.addItem(tr("Bezpośrednio przez port COM"), ("serial", 1))
        for n in (1, 2):
            self.via.addItem(tr("Przez OmniRig — RIG{n} (razem z loggerem)", n=n), ("omnirig", n))
        self.via.setToolTip(tr("Port i prędkość ustawia się wtedy w OmniRig; jako radio wybierz tam FT-847."))
        self.via.setCurrentIndex(int(cfg["omnirig_rig"]) if cfg["cat_via"] == "omnirig" else 0)
        self.via.currentIndexChanged.connect(self._via_changed)
        self._via_changed()
        self.sim = QCheckBox(tr("Symulacja radia (bez FT-847)"))
        self.sim.setChecked(cfg["simulate"])
        self.tot = QSpinBox()
        self.tot.setRange(10, 1800)
        self.tot.setSuffix(" s")
        self.tot.setValue(cfg["tx_timeout_s"])
        self.src = QComboBox()
        self.src.addItem("KiwiSDR", "kiwi")
        self.src.addItem(tr("Symulacja"), "sim")
        self.src.setCurrentIndex(max(0, self.src.findData(cfg["wf_source"])))
        self.host = QLineEdit(cfg["kiwi_host"])
        self.host.setPlaceholderText("np. adres-kiwi.example.com")
        self.kport = QSpinBox()
        self.kport.setRange(1, 65535)
        self.kport.setValue(int(cfg["kiwi_port"]))
        self.loc = QLineEdit(cfg.get("locator", ""))
        self.loc.setPlaceholderText(tr("np. JO90 — do liczenia odległości do odbiorników"))
        self.kpass = QLineEdit(cfg["kiwi_password"])
        self.kpass.setEchoMode(QLineEdit.Password)
        self.rig = QCheckBox(tr("Udostępnij radio przez rigctl (WSJT-X, logger)"))
        self.rig.setChecked(cfg["rigctl_enabled"])
        self.rport = QSpinBox()
        self.rport.setRange(1024, 65535)
        self.rport.setValue(int(cfg["rigctl_port"]))
        f.addRow("<b>Radio</b>", QLabel())
        f.addRow(tr("Połączenie:"), self.via)
        f.addRow(tr("Port COM:"), self.port)
        f.addRow(tr("Prędkość CAT:"), self.baud)
        f.addRow("", self.sim)
        f.addRow(tr("Limit nadawania (TOT):"), self.tot)
        f.addRow(tr("Twój lokator:"), self.loc)
        f.addRow("<b>Waterfall</b>", QLabel())
        f.addRow(tr("Źródło:"), self.src)
        pick = QPushButton(tr("Wybierz z listy odbiorników…"))
        pick.clicked.connect(self._pick)
        f.addRow("", pick)
        f.addRow("KiwiSDR host:", self.host)
        f.addRow("KiwiSDR port:", self.kport)
        f.addRow(tr("Hasło (jeśli wymaga):"), self.kpass)
        f.addRow(tr("<b>Dekoder</b>"), QLabel())
        self.dsrc = QComboBox()
        self.dsrc.addItem(tr("KiwiSDR — drugi kanał audio"), "kiwi")
        self.dsrc.addItem(tr("Karta dźwiękowa (wyjście audio radia)"), "card")
        self.dsrc.addItem(tr("Symulacja (test)"), "sim")
        self.dsrc.setCurrentIndex(max(0, self.dsrc.findData(cfg.get("dec_source", "kiwi"))))
        self.dsrc.currentIndexChanged.connect(self._dsrc_changed)
        self.ddev = QComboBox()
        self.ddev.addItem(tr("domyślne wejście"), "")
        from audio import input_devices
        for name in input_devices():
            self.ddev.addItem(name, name)
        if cfg.get("dec_device") and self.ddev.findData(cfg["dec_device"]) < 0:
            self.ddev.addItem(cfg["dec_device"], cfg["dec_device"])
        self.ddev.setCurrentIndex(max(0, self.ddev.findData(cfg.get("dec_device", ""))))
        self.pitch = QSpinBox()
        self.pitch.setRange(300, 1200)
        self.pitch.setSingleStep(10)
        self.pitch.setSuffix(" Hz")
        self.pitch.setValue(int(cfg.get("cw_pitch", 700)))
        self.pitch.setToolTip(tr("Wysokość tonu CW w głośniku radia — tam dekoder szuka sygnału CW z karty dźwiękowej."))
        f.addRow(tr("Źródło dźwięku:"), self.dsrc)
        f.addRow(tr("Wejście karty:"), self.ddev)
        f.addRow(tr("Ton CW radia:"), self.pitch)
        self._dsrc_changed()
        f.addRow(tr("<b>Inne programy</b>"), QLabel())
        f.addRow("", self.rig)
        f.addRow(tr("Port rigctl:"), self.rport)
        self.lang = QComboBox()
        for code, name in i18n.LANGS.items():
            self.lang.addItem(name, code)
        self.lang.setCurrentIndex(max(0, self.lang.findData(cfg.get("language", "pl"))))
        f.addRow(tr("<b>Interfejs</b>"), QLabel())
        f.addRow(tr("Język:") + " / Language:" if i18n.lang() == "pl" else tr("Język:"), self.lang)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def _dsrc_changed(self):
        card = self.dsrc.currentData() == "card"
        self.ddev.setEnabled(card)
        self.pitch.setEnabled(card)

    def _via_changed(self):
        direct = self.via.currentIndex() == 0
        self.port.setEnabled(direct)
        self.baud.setEnabled(direct)

    def _pick(self):
        self.cfg["locator"] = self.loc.text().strip().upper()
        d = SdrPicker(self.cfg, self)
        if d.exec() and d.chosen:
            r = d.chosen
            self.src.setCurrentIndex(self.src.findData("kiwi"))
            self.host.setText(r["host"])
            self.kport.setValue(r["port"])
            self.kpass.clear()
            self.cfg["kiwi_tls"] = r["tls"]

    def apply(self):
        c = self.cfg
        c["locator"] = self.loc.text().strip().upper()
        c["cat_via"], c["omnirig_rig"] = self.via.currentData()
        c["serial_port"] = self.port.currentText().strip()
        c["baud"] = int(self.baud.currentText())
        c["simulate"] = self.sim.isChecked()
        c["tx_timeout_s"] = self.tot.value()
        c["wf_source"] = self.src.currentData()
        host = self.host.text().strip()
        for pre in ("http://", "https://"):
            if host.startswith(pre):
                host = host[len(pre):]
        host = host.rstrip("/")
        if ":" in host:
            host, _, p = host.partition(":")
            if p.isdigit():
                self.kport.setValue(int(p))
        c["kiwi_host"] = host
        c["kiwi_port"] = self.kport.value()
        c["kiwi_password"] = self.kpass.text()
        c["rigctl_enabled"] = self.rig.isChecked()
        c["rigctl_port"] = self.rport.value()
        c["language"] = self.lang.currentData()
        c["dec_source"] = self.dsrc.currentData()
        c["dec_device"] = self.ddev.currentData()
        c["cw_pitch"] = self.pitch.value()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = config.load()
        i18n.set_lang(self.cfg.get("language", "pl"))
        self.setWindowTitle(f"{APP_NAME}  ·  v{VERSION}  ·  {tr('WERSJA ALFA')}")
        self.setWindowIcon(make_icon())
        self.resize(1250, 800)
        self.br = Bridge()
        self.st = dict(freq=0, mode="", ptt=False, connected=False)
        self.radio = self.wf = self.rig = self.dec = None
        self.active_rpt = None
        self._build()
        self.br.radio.connect(self.on_radio)
        self.br.row.connect(self.pan.add_row)
        self.br.wf_status.connect(self.lbl_wf.setText)
        self.br.rig_status.connect(self.lbl_rig.setText)
        self.br.dec_text.connect(self.decp.add_text)
        self.br.dec_ft.connect(self.decp.add_ft)
        self.br.dec_status.connect(self.decp.set_status)
        self.br.dec_status.connect(lambda st: self.lbl_dec.setText(st.get("src", "")))
        self.br.dec_marks.connect(self.pan.set_dec_marks)
        for sig in (self.br.wf_status, self.br.rig_status):
            sig.connect(lambda t: logging.info(t))
        self.start_all()

    # --- budowa okna ---
    def _build(self):
        root = QWidget()
        v = QVBoxLayout(root)
        panel = QFrame()
        panel.setObjectName("panel")
        top = QHBoxLayout(panel)
        top.setContentsMargins(12, 10, 12, 10)
        top.setSpacing(14)
        self.meter = AnalogMeter()
        self.meter.setFixedSize(330, 160)
        top.addWidget(self.meter)
        sel = QVBoxLayout()
        sel.setSpacing(6)
        cap = QLabel("TX")
        cap.setObjectName("dim")
        cap.setAlignment(Qt.AlignCenter)
        cap.setStyleSheet("background:transparent;")
        sel.addStretch(1)
        sel.addWidget(cap)
        self.meter_btns = {}
        for kind in ("PO", "ALC"):
            b = QPushButton(kind)
            b.setObjectName("msel")
            b.setCheckable(True)
            b.setFixedSize(46, 36)
            b.setToolTip(tr("Opis wskazówki przy nadawaniu. Radio wysyła PO albo ALC zależnie od swojego menu nr 24 "
                            "— ustaw tu to samo co w radiu."))
            b.clicked.connect(lambda _=False, k=kind: self.set_tx_meter(k))
            sel.addWidget(b)
            self.meter_btns[kind] = b
        sel.addStretch(1)
        top.addLayout(sel)
        self.set_tx_meter(self.cfg["tx_meter"])

        lcd = QFrame()
        lcd.setObjectName("lcd")
        lcd.setFixedHeight(160)
        lv = QVBoxLayout(lcd)
        lv.setContentsMargins(16, 10, 16, 10)
        lv.setSpacing(0)
        badges = QHBoxLayout()
        badges.setSpacing(8)
        self.lbl_vfo = QLabel("VFO-A")
        self.lbl_vfo.setObjectName("dim")
        self.lbl_mode = QLabel("—")
        self.lbl_mode.setObjectName("mode")
        self.lbl_tx = QLabel("RX")
        self.lbl_tx.setObjectName("tx")
        self.lbl_sql = QLabel("BUSY")
        self.lbl_sql.setObjectName("sql")
        badges.addWidget(self.lbl_vfo)
        badges.addStretch(1)
        for w in (self.lbl_sql, self.lbl_mode, self.lbl_tx):
            badges.addWidget(w)
        lv.addLayout(badges)
        lv.addStretch(1)
        self.fd = FreqDisplay()
        self.fd.tune.connect(self.tune_to)
        lv.addWidget(self.fd)
        lv.addStretch(1)
        foot = QHBoxLayout()
        self.lbl_band = QLabel("")
        self.lbl_band.setObjectName("dim")
        self.lbl_step = QLabel("")
        self.lbl_step.setObjectName("dim")
        self.lbl_cat = QLabel("● CAT")
        self.lbl_cat.setObjectName("dim")
        foot.addWidget(self.lbl_cat)
        foot.addSpacing(16)
        foot.addWidget(self.lbl_band)
        foot.addStretch(1)
        foot.addWidget(self.lbl_step)
        foot.addSpacing(10)
        alfa = QLabel(tr("ALFA"))
        alfa.setObjectName("alfa")
        alfa.setToolTip(tr("{app} v{ver} — wersja testowa", app=APP_NAME, ver=VERSION))
        foot.addWidget(alfa)
        foot.addSpacing(10)
        mhz = QLabel("MHz")
        mhz.setObjectName("dim")
        foot.addWidget(mhz)
        lv.addLayout(foot)
        top.addWidget(lcd, 1)

        self.ptt = QPushButton("PTT")
        self.ptt.setObjectName("ptt")
        self.ptt.setCheckable(True)
        self.ptt.setFixedSize(96, 110)
        self.ptt.toggled.connect(self.on_ptt)
        self.tune = QPushButton(tr("STROJENIE"))
        self.tune.setObjectName("tune")
        self.tune.setCheckable(True)
        self.tune.setFixedSize(96, 42)
        self.tune.setToolTip(tr("Nośna AM przez {s} s do strojenia tunera, potem powrót do poprzedniego modu. "
                                "Ponowne kliknięcie przerywa. Moc ustaw pokrętłem w radiu.", s=f"{TUNE_SECONDS:g}"))
        self.tune.clicked.connect(self.on_tune)
        txc = QVBoxLayout()
        txc.setSpacing(8)
        txc.addWidget(self.ptt)
        txc.addWidget(self.tune)
        top.addLayout(txc)
        v.addWidget(panel)

        bands = QHBoxLayout()
        self.band_btns = {}
        for b in BANDS:
            btn = QPushButton(f"{b[0]} {'cm' if b[0] == '70' else 'm'}")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, name=b[0]: self.go_band(name))
            bands.addWidget(btn)
            self.band_btns[b[0]] = btn
        v.addLayout(bands)

        row = QHBoxLayout()
        self.mode_btns = {}
        for m in MODE_BUTTONS:
            btn = QPushButton(m)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, m=m: self.set_mode(m))
            row.addWidget(btn)
            self.mode_btns[m] = btn
        self.narrow = QCheckBox(tr("Wąski (N)"))
        self.narrow.clicked.connect(lambda: self.set_mode(self.st["mode"].replace("-N", "")))
        row.addWidget(self.narrow)
        row.addSpacing(20)
        row.addWidget(QLabel(tr("Krok:")))
        self.step = QComboBox()
        for s in STEPS:
            self.step.addItem(f"{s / 1000:g} kHz" if s >= 1000 else f"{s} Hz", s)
        self.step.setCurrentIndex(max(0, self.step.findData(self.cfg["step_hz"])))
        self.step.currentIndexChanged.connect(self._on_step)
        row.addWidget(self.step)
        row.addWidget(QLabel(tr("Zakres:")))
        self.zoom = QComboBox()
        for k, z in ZOOMS.items():
            self.zoom.addItem(k, z)
        self.zoom.setCurrentIndex(max(0, self.zoom.findData(self.cfg["kiwi_zoom"])))
        self.zoom.currentIndexChanged.connect(self.on_zoom)
        row.addWidget(self.zoom)
        row.addWidget(QLabel(tr("Kontrast:")))
        self.wrange = QSpinBox()
        self.wrange.setRange(15, 100)
        self.wrange.setSuffix(" dB")
        self.wrange.setValue(self.cfg["wf_range"])
        self.wrange.valueChanged.connect(lambda x: self.cfg.update(wf_range=x))
        row.addWidget(self.wrange)
        row.addWidget(QLabel(tr("Poziom:")))
        self.woff = QSpinBox()
        self.woff.setRange(-40, 40)
        self.woff.setSuffix(" dB")
        self.woff.setValue(self.cfg["wf_offset"])
        self.woff.valueChanged.connect(lambda x: self.cfg.update(wf_offset=x))
        row.addWidget(self.woff)
        row.addStretch()
        v.addLayout(row)

        body = QHBoxLayout()
        self.pan = Panadapter(self.cfg)
        self.pan.clicked.connect(lambda hz: self.tune_to(int(round(hz / self.cur_step())) * self.cur_step()))
        self.pan.wheel.connect(lambda d: self.tune_step(d))
        self.decp = DecoderPanel(self.cfg)
        self.decp.power.connect(self.toggle_decoder)
        self.decp.mode_changed.connect(lambda m: self.dec and self.dec.set_mode(m))
        self.decp.rtty_changed.connect(lambda b, s: self.dec and self.dec.set_rtty(b, s))
        left = QSplitter(Qt.Vertical)
        left.setChildrenCollapsible(False)
        left.addWidget(self.pan)
        left.addWidget(self.decp)
        left.setStretchFactor(0, 3)
        left.setStretchFactor(1, 1)
        left.setSizes([480, 210])
        body.addWidget(left, 1)
        tabs = QTabWidget()
        tabs.setFixedWidth(400)
        memw = QWidget()
        side = QVBoxLayout(memw)
        side.setContentsMargins(6, 6, 6, 6)
        self.mem = QListWidget()
        self.mem.itemDoubleClicked.connect(self.recall_mem)
        side.addWidget(self.mem)
        g = QGridLayout()
        b_add = QPushButton(tr("Zapisz"))
        b_add.clicked.connect(self.add_mem)
        b_del = QPushButton(tr("Usuń"))
        b_del.clicked.connect(self.del_mem)
        g.addWidget(b_add, 0, 0)
        g.addWidget(b_del, 0, 1)
        side.addLayout(g)
        tabs.addTab(self._build_repeaters(), tr("Przemienniki"))
        tabs.addTab(memw, tr("Pamięci"))
        body.addWidget(tabs)
        v.addLayout(body, 1)
        self.setCentralWidget(root)
        self._fill_mem()
        self._fill_rpt()
        self._on_step()

        for w in self.findChildren(QPushButton):
            w.setFocusPolicy(Qt.NoFocus)

        sb = self.statusBar()
        self.lbl_radio, self.lbl_wf, self.lbl_rig = QLabel("Radio: —"), QLabel("Waterfall: —"), QLabel("")
        self.lbl_dec = QLabel("")
        for w in (self.lbl_radio, self.lbl_wf, self.lbl_dec, self.lbl_rig):
            sb.addWidget(w)

        menu = self.menuBar().addMenu(tr("&Konsola"))
        a = QAction(tr("Odbiorniki SDR…"), self)
        a.triggered.connect(self.open_sdr_picker)
        menu.addAction(a)
        a = QAction(tr("Ustawienia…"), self)
        a.triggered.connect(self.open_settings)
        menu.addAction(a)
        a = QAction(tr("Zakończ"), self)
        a.triggered.connect(self.close)
        menu.addAction(a)
        hm = self.menuBar().addMenu(tr("&Pomoc"))
        a = QAction(tr("O programie…"), self)
        a.triggered.connect(self.about)
        hm.addAction(a)

        for key, d in ((Qt.Key_Up, 1), (Qt.Key_Down, -1), (Qt.Key_Right, 1), (Qt.Key_Left, -1)):
            QShortcut(QKeySequence(key), self, lambda d=d: self.tune_step(d))
        QShortcut(QKeySequence(Qt.Key_PageUp), self, lambda: self.tune_step(10))
        QShortcut(QKeySequence(Qt.Key_PageDown), self, lambda: self.tune_step(-10))

    # --- usługi ---
    def start_all(self):
        self.radio = RadioController(self.cfg, self.br.radio.emit)
        self.radio.start()
        self.start_wf()
        if self.cfg["rigctl_enabled"]:
            self.rig = RigctlServer(self.radio, self.cfg["rigctl_port"], self.br.rig_status.emit)
            self.rig.start()
        else:
            self.lbl_rig.setText("")
        if self.cfg.get("dec_on"):
            self.start_decoder()

    def start_decoder(self):
        if self.dec:
            return
        self.dec = DecoderEngine(self.cfg, self.br.dec_text.emit, self.br.dec_ft.emit, self.br.dec_status.emit,
                                 self.br.dec_marks.emit)
        if self.st.get("freq"):
            self.dec.set_radio(self.st["freq"], self.st["mode"])
        self.dec.start()

    def stop_decoder(self):
        if self.dec:
            self.dec.stop()
            self.dec = None
        self.pan.set_dec_marks([])
        self.decp.set_status({})
        self.lbl_dec.setText("")

    def toggle_decoder(self, on):
        self.cfg["dec_on"] = on
        if on:
            self.start_decoder()
        else:
            self.stop_decoder()

    def start_wf(self):
        src = self.cfg["wf_source"]
        if src == "sim":
            self.wf = SimWaterfall(self.cfg["kiwi_zoom"], self.br.row.emit, self.br.wf_status.emit)
        elif self.cfg["kiwi_host"]:
            self.wf = KiwiWaterfall(self.cfg["kiwi_host"], self.cfg["kiwi_port"], self.cfg["kiwi_password"],
                                    self.cfg["kiwi_zoom"], self.br.row.emit, self.br.wf_status.emit,
                                    tls=self.cfg.get("kiwi_tls", False))
        else:
            self.wf = None
            self.lbl_wf.setText(tr("Waterfall: wybierz odbiornik w Konsola → Odbiorniki SDR"))
        if self.wf:
            if self.st["freq"]:
                self.wf.set_center(self.st["freq"])
            self.wf.start()

    def open_sdr_picker(self):
        d = SdrPicker(self.cfg, self)
        if d.exec() and d.chosen:
            r = d.chosen
            self.cfg.update(wf_source="kiwi", kiwi_host=r["host"], kiwi_port=r["port"], kiwi_tls=r["tls"],
                            kiwi_password="")
            config.save(self.cfg)
            if self.wf:
                self.wf.stop()
            self.pan.buf.fill(self.pan.floor)
            self.start_wf()
            if self.dec and self.cfg.get("dec_source") == "kiwi":
                self.stop_decoder()
                self.start_decoder()

    def stop_all(self):
        self.stop_decoder()
        for s in (self.rig, self.wf, self.radio):
            if s:
                s.stop()
        self.rig = self.wf = self.radio = None

    def open_settings(self):
        d = SettingsDialog(self.cfg, self)
        old_lang = self.cfg.get("language", "pl")
        if d.exec():
            d.apply()
            if self.cfg["language"] != old_lang:
                i18n.set_lang(self.cfg["language"])
                if QMessageBox.question(self, "FT-847 Console", tr(
                        "Zmiana języka zadziała po ponownym uruchomieniu. Uruchomić program ponownie teraz?")) \
                        == QMessageBox.Yes:
                    config.save(self.cfg)
                    self._restart = True
                    self.close()
                    return
            config.save(self.cfg)
            self.stop_all()
            self.start_all()

    # --- strojenie ---
    def _on_step(self):
        self.cfg["step_hz"] = self.step.currentData()
        self.lbl_step.setText(tr("KROK {step}", step=self.step.currentText()))

    def cur_step(self):
        return self.step.currentData()

    def tune_to(self, hz):
        if self.radio and hz > 0:
            self.radio.set_freq(hz)

    def tune_step(self, n):
        s = self.cur_step()
        f = self.st["freq"]
        if f:  # przyciąga do siatki kroku
            base = f // s if n > 0 else -(-f // s)
            self.tune_to((base + n) * s)

    def set_mode(self, m):
        if self.narrow.isChecked() and f"{m}-N" in MODE_TO_CODE:
            m = f"{m}-N"
        if self.radio:
            self.radio.set_mode(m)

    def go_band(self, name):
        b = next(x for x in BANDS if x[0] == name)
        freq, mode = self.cfg["band_stack"].get(name, (b[3], b[4]))
        self.tune_to(freq)
        if self.radio:
            self.radio.set_mode(mode)

    def on_ptt(self, on):
        if on and not self.st["connected"]:
            self.ptt.setChecked(False)
            return
        if self.radio:
            self.radio.set_ptt(on)

    def on_tune(self, on):
        self.tune.setChecked(self.st.get("tune", False))  # stan pokazuje dopiero odpowiedź radia
        if self.radio:
            self.radio.set_tune(on)

    def set_tx_meter(self, kind):
        self.cfg["tx_meter"] = kind
        self.meter.set_kind(kind)
        for k, b in self.meter_btns.items():
            b.setChecked(k == kind)

    def on_zoom(self):
        z = self.zoom.currentData()
        self.cfg["kiwi_zoom"] = z
        if self.wf:
            self.wf.set_zoom(z)

    # --- stan radia ---
    def _link_name(self):
        return f"OmniRig RIG{self.cfg['omnirig_rig']}" if self.cfg["cat_via"] == "omnirig" else self.cfg["serial_port"]

    def on_radio(self, st):
        old = self.st
        self.st = st
        self.fd.set(st["freq"], st["ptt"])
        base = st["mode"].replace("-N", "")
        self.lbl_mode.setText(st["mode"] or "—")
        for m, b in self.mode_btns.items():
            b.setChecked(m == base)
        self.narrow.setChecked(st["mode"].endswith("-N"))
        bnd = band_of(st["freq"])
        for n, b in self.band_btns.items():
            b.setChecked(n == bnd)
        if bnd and st["mode"] and not st.get("tune"):  # AM ze strojenia nie trafia do pamięci pasma
            self.cfg["band_stack"][bnd] = [st["freq"], st["mode"]]
        if st["ptt"]:
            self.lbl_tx.setText("TX")
            self.lbl_tx.setStyleSheet("background:#c0392b;color:white;")
            self.meter.set_tx(st["po"])
        else:
            self.lbl_tx.setText("RX")
            self.lbl_tx.setStyleSheet("background:#163a24;color:#5fe08a;")
            self.meter.set_rx(st["smeter"], st["connected"])
        if self.active_rpt and not st["ptt"] and st["freq"] != self.active_rpt["freq"]:
            self.active_rpt = None
            self._show_rpt()
        busy = st["squelch_open"] and not st["ptt"]
        self.lbl_sql.setStyleSheet("color:#5fe08a;border-color:#2e7a48;" if busy else "")
        self.lbl_band.setText(f"{bnd} {'cm' if bnd == '70' else 'm'}" if bnd else "")
        self.lbl_cat.setStyleSheet("color:#5fe08a;" if st["connected"] else "color:#c0392b;")
        self.ptt.blockSignals(True)
        self.ptt.setChecked(st["ptt"])
        self.ptt.blockSignals(False)
        self.tune.setChecked(st.get("tune", False))
        if st["freq"] != old.get("freq") or st["mode"] != old.get("mode"):
            self.pan.set_radio(st["freq"], st["mode"])
            if self.wf and st["freq"]:
                self.wf.set_center(st["freq"])
            if self.dec and st["freq"]:
                self.dec.set_radio(st["freq"], st["mode"])
        sim = tr(" (symulacja)") if self.cfg["simulate"] else ""
        if st["connected"]:
            self.lbl_radio.setText(tr("Radio: połączone {port}{sim}", port=self._link_name() if not sim else "", sim=sim))
        else:
            self.lbl_radio.setText(tr("Radio: brak połączenia — {err}", err=st["error"]))
        if st["error"] and st["connected"]:
            self.lbl_radio.setText(f"Radio: {st['error']}")

    # --- przemienniki ---
    def _build_repeaters(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        self.rpt_filter = QLineEdit()
        self.rpt_filter.setPlaceholderText(tr("Szukaj: znak, QTH, częstotliwość…"))
        self.rpt_filter.setClearButtonEnabled(True)
        self.rpt_filter.textChanged.connect(self._filter_rpt)
        lay.addWidget(self.rpt_filter)
        self.rpt = QTableWidget(0, 5)
        self.rpt.setHorizontalHeaderLabels([tr("Nazwa"), "QRG", "Shift", "CTCSS", "QTH"])
        self.rpt.verticalHeader().hide()
        self.rpt.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.rpt.setSelectionMode(QAbstractItemView.SingleSelection)
        self.rpt.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.rpt.setSortingEnabled(True)
        self.rpt.setShowGrid(False)
        self.rpt.setAlternatingRowColors(True)
        hh = self.rpt.horizontalHeader()
        for i, mode in enumerate((QHeaderView.ResizeToContents,) * 4 + (QHeaderView.Stretch,)):
            hh.setSectionResizeMode(i, mode)
        self.rpt.cellDoubleClicked.connect(lambda r, _c: self.recall_rpt(r))
        self.rpt.setToolTip(tr("Dwuklik: ustaw radio na przemiennik (QRG, przesunięcie, CTCSS)"))
        lay.addWidget(self.rpt, 1)
        self.rpt_info = QLabel("")
        self.rpt_info.setObjectName("dim")
        self.rpt_info.setWordWrap(True)
        lay.addWidget(self.rpt_info)
        g = QGridLayout()
        for i, (txt, fn) in enumerate((("Importuj CSV / Excel…", self.import_rpt), ("Zapisz wzór CSV…", self.save_template),
                                       ("Usuń", self.del_rpt), ("Wyczyść listę", self.clear_rpt))):
            b = QPushButton(tr(txt))
            b.clicked.connect(fn)
            g.addWidget(b, i // 2, i % 2)
        lay.addLayout(g)
        return w

    def _fill_rpt(self):
        self.rpt.setSortingEnabled(False)
        self.rpt.setRowCount(0)
        for idx, r in enumerate(self.cfg["repeaters"]):
            row = self.rpt.rowCount()
            self.rpt.insertRow(row)
            off = r["offset"]
            vals = [(r["name"], r["name"]),
                    (f"{r['freq'] / 1e6:.4f}", r["freq"]),
                    (f"{off / 1e6:+.1f}" if off else "simp.", off),
                    (f"{r['ctcss']:.1f}" if r["ctcss"] else "—", r["ctcss"]),
                    (r["qth"], r["qth"])]
            for c, (txt, key) in enumerate(vals):
                it = SortItem(txt, key)
                it.setData(Qt.UserRole, idx)
                if c in (1, 2, 3):
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.rpt.setItem(row, c, it)
        self.rpt.setSortingEnabled(True)
        self.rpt.sortByColumn(1, Qt.AscendingOrder)
        self._filter_rpt()

    def _filter_rpt(self):
        q = self.rpt_filter.text().strip().lower()
        shown = 0
        for row in range(self.rpt.rowCount()):
            txt = " ".join(self.rpt.item(row, c).text().lower() for c in range(5))
            hide = bool(q) and q not in txt
            self.rpt.setRowHidden(row, hide)
            shown += not hide
        n = len(self.cfg["repeaters"])
        self.rpt_info.setText(tr("{shown} z {n} przemienników", shown=shown, n=n) if n else
                              tr("Lista jest pusta — zaimportuj plik CSV lub Excel."))

    def _rpt_index(self, row=None):
        row = self.rpt.currentRow() if row is None else row
        it = self.rpt.item(row, 0) if row >= 0 else None
        return it.data(Qt.UserRole) if it else None

    def recall_rpt(self, row):
        i = self._rpt_index(row)
        if i is None or not self.radio:
            return
        r = self.cfg["repeaters"][i]
        self.tune_to(r["freq"])
        self.radio.set_mode(r.get("mode") or "FM")
        self.radio.set_repeater(r["offset"], r["ctcss"])
        self.active_rpt = r
        self._show_rpt()

    def _show_rpt(self):
        r = self.active_rpt
        if not r:
            self.lbl_vfo.setText("VFO-A")
            return
        parts = [r["name"]]
        if r["offset"]:
            parts.append(f"{'+' if r['offset'] > 0 else '−'}{abs(r['offset']) / 1e6:g} MHz")
        if r["ctcss"]:
            parts.append(f"T {r['ctcss']:.1f}")
        self.lbl_vfo.setText(tr("PRZEMIENNIK") + "  " + "  ·  ".join(parts))

    def import_rpt(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Importuj przemienniki"), "",
                                              tr("Listy (*.csv *.txt *.xlsx *.xlsm);;Wszystkie pliki (*)"))
        if not path:
            return
        try:
            new, report = repeaters.load(path)
        except Exception as e:
            QMessageBox.warning(self, "Import", tr("Nie udało się wczytać pliku:\n{e}", e=e))
            return
        if not new:
            QMessageBox.warning(self, "Import", report)
            return
        if self.cfg["repeaters"]:
            box = QMessageBox(self)
            box.setWindowTitle("Import")
            box.setText(tr("{report}\n\nCo zrobić z obecną listą ({n} pozycji)?", report=report, n=len(self.cfg["repeaters"])))
            add = box.addButton(tr("Dopisz"), QMessageBox.AcceptRole)
            box.addButton(tr("Zastąp"), QMessageBox.DestructiveRole)
            cancel = box.addButton(tr("Anuluj"), QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is cancel:
                return
            if box.clickedButton() is add:
                have = {(r["name"], r["freq"]) for r in self.cfg["repeaters"]}
                new = self.cfg["repeaters"] + [r for r in new if (r["name"], r["freq"]) not in have]
        else:
            QMessageBox.information(self, "Import", report)
        self.cfg["repeaters"] = new
        config.save(self.cfg)
        self._fill_rpt()

    def save_template(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Wzór listy przemienników"), tr("przemienniki.csv"), "CSV (*.csv)")
        if path:
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                f.write(repeaters.TEMPLATE_EN if i18n.lang() == "en" else repeaters.TEMPLATE)

    def del_rpt(self):
        i = self._rpt_index()
        if i is not None:
            del self.cfg["repeaters"][i]
            config.save(self.cfg)
            self._fill_rpt()

    def clear_rpt(self):
        if self.cfg["repeaters"] and QMessageBox.question(
                self, tr("Wyczyść"), tr("Usunąć wszystkie {n} przemienniki z listy?", n=len(self.cfg["repeaters"]))) \
                == QMessageBox.Yes:
            self.cfg["repeaters"] = []
            config.save(self.cfg)
            self._fill_rpt()

    # --- pamięci ---
    def _fill_mem(self):
        self.mem.clear()
        for m in self.cfg["memories"]:
            it = QListWidgetItem(f"{m['name']}\n   {fmt_freq(m['freq'])}  {m['mode']}")
            self.mem.addItem(it)

    def add_mem(self):
        if not self.st["freq"]:
            return
        name, ok = QInputDialog.getText(self, tr("Pamięć"), tr("Nazwa:"), text=fmt_freq(self.st["freq"]))
        if ok:
            self.cfg["memories"].append(dict(name=name or "?", freq=self.st["freq"], mode=self.st["mode"]))
            self._fill_mem()
            config.save(self.cfg)

    def del_mem(self):
        i = self.mem.currentRow()
        if i >= 0:
            del self.cfg["memories"][i]
            self._fill_mem()
            config.save(self.cfg)

    def recall_mem(self, _item):
        m = self.cfg["memories"][self.mem.currentRow()]
        self.tune_to(m["freq"])
        if self.radio and m["mode"]:
            self.radio.set_mode(m["mode"])

    def about(self):
        QMessageBox.about(self, tr("O programie {app}", app=APP_NAME), f"""
            <h2>{APP_NAME}</h2>
            <p><b>{tr("Wersja {ver}", ver=VERSION)}</b> &nbsp;<span style="color:#ff9f1a"><b>{tr("WERSJA ALFA")}</b></span></p>
            <p>{tr("Panel sterowania Yaesu FT-847 przez CAT z waterfallem z KiwiSDR, listą przemienników "
                   "i serwerem rigctl dla WSJT-X i loggerów.")}</p>
            <p>{tr("Program w całości napisany przez Claude (Anthropic).")}</p>
            <p style="color:#ff9f1a">{tr("To wersja testowa: mogą się zdarzać błędy. Przy próbach nadawania używaj "
                                         "sztucznego obciążenia lub małej mocy.")}</p>
            <p>{tr("Ustawienia: {path}", path=config.PATH)}</p>
            <p><a href="{REPO_URL}">{REPO_URL}</a></p>""")

    def closeEvent(self, e):
        self.stop_all()
        config.save(self.cfg)
        e.accept()
        if getattr(self, "_restart", False):
            from PySide6.QtCore import QProcess
            args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
            QProcess.startDetached(sys.executable, args)


def setup_log():
    path = os.path.join(os.path.dirname(config.PATH), "ft847console.log")
    logging.basicConfig(filename=path, filemode="w", level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(threadName)s %(levelname)s %(message)s")
    logging.info("%s v%s start, ustawienia: %s", APP_NAME, VERSION, config.PATH)

    def hook(t, v, tb):
        logging.error("Nieobsłużony wyjątek:\n%s", "".join(traceback.format_exception(t, v, tb)))
    sys.excepthook = hook
    import threading
    threading.excepthook = lambda a: hook(a.exc_type, a.exc_value, a.exc_traceback)


def main():
    setup_log()
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    w = MainWindow()
    w.show()
    if not w.cfg["kiwi_host"] and w.cfg["wf_source"] == "kiwi":
        QMessageBox.information(w, "KiwiSDR", tr("Wybierz odbiornik KiwiSDR w Konsola → Odbiorniki SDR."))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
