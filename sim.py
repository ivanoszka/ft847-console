"""Symulowany FT-847 udający port szeregowy (do testów bez radia)."""
import math
import time

from cat import bcd_to_freq, freq_to_bcd


class SimFT847:
    def __init__(self):
        self.freq = 14_074_000
        self.mode = 0x01
        self.ptt = False
        self.mic_ptt = False  # do testów: PTT wciśnięty na mikrofonie
        self.cat = False
        self._in = bytearray()
        self._out = bytearray()

    def reset_input_buffer(self):
        self._out.clear()

    def write(self, data):
        self._in += data
        while len(self._in) >= 5:
            c, self._in = bytes(self._in[:5]), self._in[5:]
            self._handle(c)
        time.sleep(0.005)

    def read(self, n):
        d, self._out = bytes(self._out[:n]), self._out[n:]
        return d

    def close(self):
        pass

    def _handle(self, c):
        op = c[4]
        if op == 0x00:
            self.cat = True
        elif op == 0x80:
            self.cat = False
        if not self.cat:
            return
        if op == 0x01:
            self.freq = bcd_to_freq(c)
        elif op == 0x07:
            self.mode = c[0]
        elif op == 0x08:
            self.ptt = True
        elif op == 0x88:
            self.ptt = False
        elif op == 0x03:
            self._out += freq_to_bcd(self.freq) + bytes([self.mode])
        elif op == 0xE7:
            s = int(8 + 6 * math.sin(time.time() * 0.7) + 3 * math.sin(time.time() * 5.3))
            self._out.append(max(0, min(31, s)))
        elif op == 0xF7:
            tx = self.ptt or self.mic_ptt
            self._out.append((0x00 if tx else 0x80) | ((8 if self.mode & 0x7F == 0x04 else 20) if tx else 0))
