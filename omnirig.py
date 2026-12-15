"""Połączenie z radiem przez OmniRig (COM), żeby konsola i logger mogły używać FT-847 jednocześnie.

Port COM otwiera OmniRig. Konsola wysyła te same 5-bajtowe komendy przez SendCustomCommand,
a odpowiedź przychodzi zdarzeniem CustomReply (OmniRig odsyła ją tylko temu klientowi, który pytał).
"""
import threading

import pythoncom
import pywintypes
import win32com.client.dynamic
import win32com.server.policy
import win32com.server.util

from i18n import tr

PROGID = "OmniRig.OmniRigX"
IID_EVENTS = pywintypes.IID("{2219175F-E561-47E7-AD17-73C4D8891AA1}")  # IOmniRigXEvents
DISPID_CUSTOM_REPLY = 5
ST_ONLINE = 4
STATUS = {0: "OmniRig: RIG{n} nie ma wybranego radia", 1: "OmniRig: RIG{n} jest wyłączony",
          2: "OmniRig: port COM jest zajęty przez inny program", 3: "OmniRig: radio nie odpowiada"}

# FT-847PST pyta też o VFO SAT (komendy 13 i 23). Poza trybem SAT radio na nie milczy,
# więc OmniRig co chwilę traci łączność i blokuje kolejkę na czas TimeoutMs.
PST_HINT = "OmniRig: wybierz w nim profil FT-847 zamiast FT-847PST (ten poza trybem SAT traci łączność)"


class _Events:
    """Odbiornik zdarzeń OmniRig; wywoływany z wątków COM (MTA), więc nie wymaga pętli komunikatów."""
    _public_methods_ = []

    def __init__(self, on_reply):
        self.on_reply = on_reply

    def _query_interface_(self, iid):
        if iid == IID_EVENTS:
            return win32com.server.util.wrap(self, usePolicy=_EventPolicy)
        return 0


class _EventPolicy(win32com.server.policy.BasicWrapPolicy):
    def _invokeex_(self, dispid, lcid, flags, args, kwargs, provider):
        if dispid == DISPID_CUSTOM_REPLY and len(args) == 3:
            self._obj_.on_reply(int(args[0]), bytes(args[1] or b""), bytes(args[2] or b""))

    def _invoke_(self, dispid, lcid, flags, args):
        return (0, 0, self._invokeex_(dispid, lcid, flags, args, None, None))

    def _query_interface_(self, iid):
        return self._obj_._query_interface_(iid)


class OmniRigPort:
    """Zastępuje port szeregowy w FT847Link. Używać i zamykać w tym samym wątku."""
    shared = True   # radia używają też inne programy: nie wyłączaj CAT ani cudzego PTT
    timeout = 2.0   # komenda czeka w kolejce OmniRig za jego własnymi odpytaniami

    def __init__(self, rig=1, progid=PROGID):
        self.n = rig
        self._want = None
        self._reply = b""
        self._got = threading.Event()
        self._cp = self._cookie = None
        pythoncom.CoInitializeEx(pythoncom.COINIT_MULTITHREADED)
        try:
            try:
                self.app = win32com.client.dynamic.Dispatch(progid)
            except pywintypes.com_error as e:
                raise OSError(tr("OmniRig nie jest zainstalowany albo się nie uruchamia")) from e
            self.rig = self.app.Rig1 if rig == 1 else self.app.Rig2
            cpc = self.app._oleobj_.QueryInterface(pythoncom.IID_IConnectionPointContainer)
            self._cp = cpc.FindConnectionPoint(IID_EVENTS)
            sink = win32com.server.util.wrap(_Events(self._on_reply), usePolicy=_EventPolicy)
            self._cookie = self._cp.Advise(sink)
        except Exception:
            self._release()
            raise

    def _on_reply(self, n, command, reply):
        if n == self.n and command == self._want:
            self._reply = reply
            self._got.set()

    def status_error(self):
        """Opis problemu albo "" gdy OmniRig ma łączność z radiem."""
        st = self.rig.Status
        if st == ST_ONLINE:
            return ""
        return self._no_reply() if st not in (0, 1, 2) else tr(STATUS[st], n=self.n)

    def _no_reply(self):
        return tr(PST_HINT if str(self.rig.RigType).upper() == "FT-847PST" else STATUS[3])

    def transact(self, data, reply):
        # Bez łączności OmniRig kolejkuje komendy i wykonałby je później (także PTT), więc wtedy nic nie wysyłamy.
        err = self.status_error()
        if err:
            raise TimeoutError(err)
        self._want = data if reply else None
        self._got.clear()
        self.rig.SendCustomCommand(data, reply, "")
        if not reply:
            return b""
        ok = self._got.wait(self.timeout)
        self._want = None
        if not ok or len(self._reply) != reply:
            raise TimeoutError(self.status_error() or self._no_reply())
        return self._reply

    def close(self):
        try:
            # poczekaj, aż OmniRig wyśle to, co jest w kolejce (np. wyłączenie PTT), zanim się odłączymy
            self.transact(bytes([0, 0, 0, 0, 0xF7]), 1)
        except Exception:
            pass
        self._release()

    def _release(self):
        try:
            if self._cp is not None and self._cookie is not None:
                self._cp.Unadvise(self._cookie)
        except pywintypes.com_error:
            pass
        self._cp = self.rig = self.app = None
        pythoncom.CoUninitialize()
