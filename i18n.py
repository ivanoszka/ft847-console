"""Tłumaczenia interfejsu. Kluczem jest tekst polski; tr() zwraca wersję w wybranym języku.

Użycie: tr("Krok:")  albo  tr("{n} z {m} przemienników", n=3, m=10)
"""
LANGS = {"pl": "Polski", "en": "English"}
_lang = "pl"

EN = {
    # okno główne
    "Kółko myszy nad cyfrą stroi tę cyfrę · dwuklik: wpisz częstotliwość":
        "Mouse wheel over a digit tunes that digit · double-click: enter frequency",
    "Częstotliwość": "Frequency",
    "{app} v{ver} — wersja testowa": "{app} v{ver} — test version",
    "Wąski (N)": "Narrow (N)",
    "Krok:": "Step:",
    "Zakres:": "Span:",
    "STROJENIE": "TUNE",
    "Nośna AM przez {s} s do strojenia tunera, potem powrót do poprzedniego modu. "
    "Ponowne kliknięcie przerywa. Moc ustaw pokrętłem w radiu.":
        "AM carrier for {s} s to tune an antenna tuner, then back to the previous mode. "
        "Click again to stop. Set the power with the radio's knob.",
    "Opis wskazówki przy nadawaniu. Radio wysyła PO albo ALC zależnie od swojego menu nr 24 "
    "— ustaw tu to samo co w radiu.":
        "Label for the needle on transmit. The radio sends PO or ALC depending on its menu #24 "
        "— set the same here as in the radio.",
    "Strojenie: radio nie przełączyło się na AM": "Tune: the radio did not switch to AM",
    "Strojenie: radio nie nadaje (poza pasmem?)": "Tune: the radio is not transmitting (out of band?)",
    "Kontrast:": "Contrast:",
    "Poziom:": "Level:",
    "Zapisz": "Save",
    "Usuń": "Delete",
    "Pamięci": "Memories",
    "Przemienniki": "Repeaters",
    "&Konsola": "&Console",
    "&Pomoc": "&Help",
    "Odbiorniki SDR…": "SDR receivers…",
    "Ustawienia…": "Settings…",
    "Zakończ": "Exit",
    "O programie…": "About…",
    "Waterfall: wybierz odbiornik w Konsola → Odbiorniki SDR":
        "Waterfall: choose a receiver in Console → SDR receivers",
    "KROK {step}": "STEP {step}",
    "Radio: połączone {port}{sim}": "Radio: connected {port}{sim}",
    " (symulacja)": " (simulation)",
    "Radio: brak połączenia — {err}": "Radio: not connected — {err}",
    "PRZEMIENNIK": "REPEATER",
    "Wybierz odbiornik KiwiSDR w Konsola → Odbiorniki SDR.":
        "Choose a KiwiSDR receiver in Console → SDR receivers.",
    # przemienniki
    "Szukaj: znak, QTH, częstotliwość…": "Search: callsign, QTH, frequency…",
    "Nazwa": "Name",
    "Dwuklik: ustaw radio na przemiennik (QRG, przesunięcie, CTCSS)":
        "Double-click: set the radio to the repeater (QRG, shift, CTCSS)",
    "Importuj CSV / Excel…": "Import CSV / Excel…",
    "Zapisz wzór CSV…": "Save CSV template…",
    "Wyczyść listę": "Clear list",
    "{shown} z {n} przemienników": "{shown} of {n} repeaters",
    "Lista jest pusta — zaimportuj plik CSV lub Excel.": "The list is empty — import a CSV or Excel file.",
    "Importuj przemienniki": "Import repeaters",
    "Listy (*.csv *.txt *.xlsx *.xlsm);;Wszystkie pliki (*)": "Lists (*.csv *.txt *.xlsx *.xlsm);;All files (*)",
    "Nie udało się wczytać pliku:\n{e}": "Could not read the file:\n{e}",
    "{report}\n\nCo zrobić z obecną listą ({n} pozycji)?": "{report}\n\nWhat to do with the current list ({n} entries)?",
    "Dopisz": "Append",
    "Zastąp": "Replace",
    "Anuluj": "Cancel",
    "Wzór listy przemienników": "Repeater list template",
    "przemienniki.csv": "repeaters.csv",
    "Wyczyść": "Clear",
    "Usunąć wszystkie {n} przemienniki z listy?": "Remove all {n} repeaters from the list?",
    "Pamięć": "Memory",
    "Nazwa:": "Name:",
    "Wczytano {n} przemienników (pominięto {s} wierszy). Kolumny: {c}.":
        "Loaded {n} repeaters (skipped {s} rows). Columns: {c}.",
    "Nie znalazłem nagłówka z kolumną częstotliwości (np. „Nazwa; Częstotliwość; Przesunięcie; CTCSS; QTH”).":
        "No header row with a frequency column found (e.g. “Name; Frequency; Offset; CTCSS; QTH”).",
    # odbiorniki SDR
    "Odbiorniki SDR (KiwiSDR) według krajów": "SDR receivers (KiwiSDR) by country",
    "Szukaj: kraj, miejscowość, znak, antena…": "Search: country, town, callsign, antenna…",
    "Tylko wpuszczające programy": "Only those allowing apps",
    "Część odbiorników wpuszcza tylko przeglądarkę — z konsoli nie zadziałają.":
        "Some receivers allow only web browsers — they won't work from the console.",
    "Tylko z wolnym miejscem": "Only with free slots",
    "Kraj / odbiornik": "Country / receiver",
    "Miejscowość": "Location",
    "Użytk.": "Users",
    "Programy": "Apps",
    "Odległość": "Distance",
    "Antena": "Antenna",
    "Pobieram listę odbiorników…": "Downloading the receiver list…",
    "Użyj tego odbiornika": "Use this receiver",
    "błąd: {e}": "error: {e}",
    "nie": "no",
    "{host} — przez serwer pośredniczący kiwisdr.com, bywa niedostępny":
        "{host} — via the kiwisdr.com proxy, sometimes unavailable",
    "{shown} odbiorników w {n} krajach · lista: {src}": "{shown} receivers in {n} countries · list: {src}",
    " · podaj swój lokator w Ustawieniach, żeby widzieć odległość": " · enter your locator in Settings to see distances",
    "internet": "online",
    "kopia lokalna (brak internetu)": "local copy (offline)",
    "Polska": "Poland",
    "Inne / nieznany": "Other / unknown",
    # ustawienia
    "Ustawienia": "Settings",
    "Symulacja radia (bez FT-847)": "Simulate the radio (no FT-847)",
    "Symulacja": "Simulation",
    "np. JO90 — do liczenia odległości do odbiorników": "e.g. JO90 — used for distances to receivers",
    "Udostępnij radio przez rigctl (WSJT-X, logger)": "Share the radio via rigctl (WSJT-X, logger)",
    "Port COM:": "COM port:",
    "Połączenie:": "Connection:",
    "Bezpośrednio przez port COM": "Directly via COM port",
    "Przez OmniRig — RIG{n} (razem z loggerem)": "Via OmniRig — RIG{n} (together with a logger)",
    "Port i prędkość ustawia się wtedy w OmniRig; jako radio wybierz tam FT-847.":
        "The port and baud rate are then set in OmniRig; choose FT-847 as the rig there.",
    "OmniRig nie jest zainstalowany albo się nie uruchamia": "OmniRig is not installed or does not start",
    "OmniRig: RIG{n} nie ma wybranego radia": "OmniRig: no rig is selected for RIG{n}",
    "OmniRig: RIG{n} jest wyłączony": "OmniRig: RIG{n} is disabled",
    "OmniRig: port COM jest zajęty przez inny program": "OmniRig: the COM port is in use by another program",
    "OmniRig: wybierz w nim profil FT-847 zamiast FT-847PST (ten poza trybem SAT traci łączność)":
        "OmniRig: choose the FT-847 profile there instead of FT-847PST (that one loses the connection outside SAT mode)",
    "OmniRig: radio nie odpowiada": "OmniRig: the radio is not responding",
    "Prędkość CAT:": "CAT baud rate:",
    "Limit nadawania (TOT):": "TX time limit (TOT):",
    "Twój lokator:": "Your locator:",
    "Źródło:": "Source:",
    "Wybierz z listy odbiorników…": "Choose from the receiver list…",
    "Hasło (jeśli wymaga):": "Password (if required):",
    "Port rigctl:": "rigctl port:",
    "<b>Inne programy</b>": "<b>Other programs</b>",
    "<b>Interfejs</b>": "<b>Interface</b>",
    "Język:": "Language:",
    "Zmiana języka zadziała po ponownym uruchomieniu. Uruchomić program ponownie teraz?":
        "The language change takes effect after a restart. Restart the program now?",
    # o programie
    "O programie {app}": "About {app}",
    "Wersja {ver}": "Version {ver}",
    "WERSJA ALFA": "ALPHA VERSION",
    "ALFA": "ALPHA",
    "Panel sterowania Yaesu FT-847 przez CAT z waterfallem z KiwiSDR, listą przemienników "
    "i serwerem rigctl dla WSJT-X i loggerów.":
        "Yaesu FT-847 CAT control panel with a KiwiSDR waterfall, a repeater list "
        "and a rigctl server for WSJT-X and loggers.",
    "To wersja testowa: mogą się zdarzać błędy. Przy próbach nadawania używaj sztucznego "
    "obciążenia lub małej mocy.":
        "This is a test version and may contain bugs. Use a dummy load or low power when testing transmit.",
    "Program w całości napisany przez Claude (Anthropic).": "Written entirely by Claude (Anthropic).",
    "Ustawienia: {path}": "Settings: {path}",
    # KiwiSDR
    "KiwiSDR: łączę z {host}:{port}…": "KiwiSDR: connecting to {host}:{port}…",
    "KiwiSDR: {e} — ponawiam za {s} s": "KiwiSDR: {e} — retrying in {s} s",
    "KiwiSDR: {host} — połączony": "KiwiSDR: {host} — connected",
    "KiwiSDR: {host} — odbieram waterfall ({k} kHz)": "KiwiSDR: {host} — receiving waterfall ({k} kHz)",
    "KiwiSDR: częstotliwość poza zakresem 0–30 MHz": "KiwiSDR: frequency outside 0–30 MHz",
    "serwer zamknął połączenie": "server closed the connection",
    "{host} wpuszcza tylko przeglądarkę, nie programy — wybierz inny: Konsola → Odbiorniki SDR":
        "{host} allows only web browsers, not apps — choose another: Console → SDR receivers",
    "wszystkie kanały dla programów ({v}) zajęte": "all app channels ({v}) are busy",
    "odbiornik wymaga hasła albo jest pełny": "the receiver needs a password or is full",
    "odbiornik pozwala na jedno połączenie z Twojego IP (zamknij go w przeglądarce)":
        "the receiver allows one connection per IP (close it in your browser)",
    "odbiornik wyłączony": "the receiver is down",
    "Waterfall: symulacja": "Waterfall: simulation",
    # radio / rigctl
    "brak odpowiedzi radia": "no response from the radio",
    "TOT: nadawanie wyłączone po limicie czasu": "TOT: transmit stopped after the time limit",
    "Brak odpowiedzi radia (CAT)": "No response from the radio (CAT)",
    "rigctl: nie mogę otworzyć portu {port} ({e})": "rigctl: cannot open port {port} ({e})",
    "rigctl 127.0.0.1:{port} — klientów: {n}": "rigctl 127.0.0.1:{port} — clients: {n}",
    # dekoder
    "DEKODER": "DECODER",
    "CZYŚĆ": "CLEAR",
    "Czyści okno dekodera": "Clears the decoder window",
    "Włącza dekoder. Dźwięk bierze z KiwiSDR albo z karty dźwiękowej (Konsola → Ustawienia → Dekoder).":
        "Turns the decoder on. Audio comes from the KiwiSDR or from a sound card (Console → Settings → Decoder).",
    "Sam rozpoznaje: FT8/FT4 po częstotliwości, a RTTY i CW po widmie (w modzie CW radia, gdy nie ma pary tonów RTTY, zakłada CW).":
        "Detects by itself: FT8/FT4 by frequency, RTTY and CW by the spectrum (with the radio in CW and no RTTY tone pair, it assumes CW).",
    "Szybkość i przesuw RTTY. Krótkofalowcy: 45,45 Bd / 170 Hz; DWD (pogoda): 50 Bd / 450 Hz.":
        "RTTY speed and shift. Amateurs: 45.45 Bd / 170 Hz; DWD (weather): 50 Bd / 450 Hz.",
    "Zaznacz transmisję na wodospadzie (kliknij ją) i włącz DEKODER. "
    "FT8/FT4 dekoduje całe podpasmo co 15 / 7,5 s — zegar PC musi być dokładny.":
        "Select a transmission on the waterfall (click it) and turn the DECODER on. "
        "FT8/FT4 decodes the whole sub-band every 15 / 7.5 s — the PC clock must be accurate.",
    "AUTO: szukam sygnału…": "AUTO: looking for a signal…",
    "okno za {s} s": "next slot in {s} s",
    "<b>Dekoder</b>": "<b>Decoder</b>",
    "KiwiSDR — drugi kanał audio": "KiwiSDR — a second audio channel",
    "Karta dźwiękowa (wyjście audio radia)": "Sound card (the radio's audio output)",
    "Symulacja (test)": "Simulation (test)",
    "domyślne wejście": "default input",
    "Wysokość tonu CW w głośniku radia — tam dekoder szuka sygnału CW z karty dźwiękowej.":
        "CW tone pitch in the radio's speaker — where the decoder looks for CW coming from the sound card.",
    "Źródło dźwięku:": "Audio source:",
    "Wejście karty:": "Sound card input:",
    "Ton CW radia:": "Radio CW pitch:",
    "Audio: nie mogę otworzyć wejścia ({e})": "Audio: cannot open the input ({e})",
    "Audio: symulacja": "Audio: simulation",
    "Audio: w systemie nie ma wejścia dźwięku": "Audio: the system has no audio input",
    "Audio: brak modułu sounddevice": "Audio: the sounddevice module is missing",
    "Audio: nie ma urządzenia „{d}”": "Audio: there is no device “{d}”",
    "Audio: {d} ({r} Hz)": "Audio: {d} ({r} Hz)",
    "Audio: wybierz odbiornik Kiwi albo kartę dźwiękową w ustawieniach":
        "Audio: choose a Kiwi receiver or a sound card in the settings",
    "Audio Kiwi: {e}": "Kiwi audio: {e}",
    "Audio Kiwi: {e} — ponawiam za {s} s": "Kiwi audio: {e} — retrying in {s} s",
    "Audio Kiwi: {host} — odbieram": "Kiwi audio: {host} — receiving",
}


def set_lang(lang):
    global _lang
    _lang = lang if lang in LANGS else "pl"


def lang():
    return _lang


def tr(text, **kw):
    if _lang == "en":
        text = EN.get(text, text)
    return text.format(**kw) if kw else text
