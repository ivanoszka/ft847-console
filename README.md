# FT-847 Console

**A PC control console for the Yaesu FT-847, with a KiwiSDR waterfall, a CW / RTTY / FT8 / FT4 decoder, a repeater
list and a rigctl server.**
**Konsola PC do Yaesu FT-847 z waterfallem z KiwiSDR, dekoderem CW / RTTY / FT8 / FT4, listą przemienników i serwerem
rigctl.**

> 🤖 **This program was written entirely by Claude (Anthropic) using Claude Code**: the code, the user interface, the
> FT-847 CAT driver, the KiwiSDR client, the translations, this README and the build script. A ham radio operator
> provided the idea, tested it on a real FT-847 and reported what to fix.
>
> 🤖 **Program w całości napisał Claude (Anthropic) w Claude Code**: kod, interfejs, sterownik CAT FT-847, klient
> KiwiSDR, tłumaczenia, to README i skrypt budowania. Krótkofalowiec dał pomysł, testował program na prawdziwym
> FT-847 i zgłaszał, co poprawić.

> ⚠️ **Alpha version / wersja alfa (0.1.4-alfa).** It may contain bugs. When testing transmit, use a dummy load or
> low power. / Mogą być błędy. Przy próbach nadawania używaj sztucznego obciążenia lub małej mocy.

![Main window](docs/main-en.png)

---

## English

### Features
- **CAT control of the FT-847** (the radio's 5-byte binary protocol, 4800/9600/57600 baud, 8N2): frequency, mode
  (including narrow variants), PTT, band buttons that remember the last frequency on each band, tuning steps,
  memories.
- **Analog needle meter** that shows the S-meter on receive and PO (power out) on transmit.
- **Frequency display** in the style of a segment display. The mouse wheel over a digit tunes that digit; double-click
  to type a frequency.
- **PTT** from the program, with a TX time limit (TOT). PTT pressed on the microphone or a footswitch is also
  detected and shown.
- **TUNE button**: sends an AM carrier for 5 seconds for tuning an antenna tuner, then returns to the previous mode.
  Click again, or change frequency or mode, to stop early.
- **PO / ALC selector** next to the meter. It sets the label of the transmit scale; match it to menu #24 in the radio.
- **Waterfall and spectrum from a public KiwiSDR receiver**, following the radio's VFO. Click a signal to tune to it.
- **Decoder under the waterfall: CW, RTTY, FT8 and FT4** (new in 0.1.4). Click a transmission on the waterfall and
  turn the DECODER on. **AUTO** picks the mode by itself: FT8/FT4 by the frequency, RTTY and CW by the spectrum
  (with the radio in CW and no RTTY tone pair, it assumes CW). You can also choose the mode by hand. **CLEAR** empties the window. Green
  dashed lines on the waterfall show where the decoder is listening. Details below.
- **SDR receiver picker**: about 850 public KiwiSDRs grouped by country. The country comes from each receiver's GPS
  position. The list shows users, SNR, antenna and the distance from your locator. By default it lists only
  receivers that allow apps.
- **Repeater list** imported from CSV or Excel, with automatic column detection (Polish and English headers, CHIRP
  CSV). Double-click a repeater to set the frequency, FM, the shift direction and size, and the CTCSS tone.
- **rigctl server** (Hamlib NET rigctl) on `127.0.0.1:4532`, so WSJT-X or a logger can use the radio at the same
  time as the console.
- **OmniRig** (Windows): the console can reach the radio through OmniRig, so a logger that uses OmniRig can work at the
  same time. New in 0.1.2 and not yet confirmed on a real radio.
- **Languages:** Polish and English (Settings → Language).
- **Simulator** for trying the program without a radio.

### Running
- **Windows exe:** download `FT847Console.exe` from [Releases](https://github.com/ivanoszka/ft847-console/releases) and run it. Settings are stored in `config.json`
  next to the exe.
- **From source:** Python 3.11+

  ```
  pip install -r requirements.txt
  python main.py
  ```
- **Building the exe:** `pip install pyinstaller`, then `python build.py`. The result is `dist/FT847Console.exe`.

### Connecting the radio
1. Connect the FT-847 CAT socket (DB-9, RS-232) to the PC, for example with a USB–RS-232 adapter.
2. Set the CAT baud rate in the radio's menu. Use the same rate in **Console → Settings**.
3. In Settings, choose the COM port and untick **Simulate the radio**.

### KiwiSDR etiquette
Each KiwiSDR owner decides how many channels are available to programs other than web browsers (`ext_api`). Some
receivers allow browsers only and close app connections after about 10 seconds. The console respects that
setting. In the picker, choose receivers marked as allowing apps.

### WSJT-X / loggers
Rig: **Hamlib NET rigctl**, Network Server: `127.0.0.1:4532`, PTT method: CAT.

### Decoder (CW / RTTY / FT8 / FT4)
![Decoder](docs/decoder-en.png)

- **Audio source** (Console → Settings → Decoder):
  - *KiwiSDR*: the console opens a second channel (audio) on the same KiwiSDR. No cables are needed, but it decodes
    what the remote receiver hears, not your radio. The audio joins the waterfall's session (like a web browser), so
    it also works on receivers that allow only one connection per address.
  - *Sound card*: connect the FT-847 audio output (for example the DATA socket, or the headphone output) to a PC sound
    card or an interface such as a SignaLink. Set the radio's CW tone pitch in Settings, so CW is found where the radio
    puts it. Not yet tested with a real radio.
  - *Simulation*: generated test signals, for trying the decoder without a receiver.
- **CW**: finds the strongest tone near the selected frequency and follows it. Speed is measured automatically
  (about 5–50 WPM). Good machine-sent CW decodes well; weak, fading or hand-sent signals produce errors.
- **RTTY**: finds the mark/space pair and detects reversed polarity by itself. In AUTO it also picks the shift (170,
  450 or 850 Hz) and the usual speed for it; in RTTY mode you choose them: 45.45 Bd / 170 Hz for amateurs, 50 Bd /
  450 Hz for the DWD weather broadcasts (4583, 7646, 10100.8 kHz, good for testing).
- **FT8 / FT4**: decodes the whole 3 kHz sub-band every 15 s (FT8) or 7.5 s (FT4), like WSJT-X: time, SNR, DT,
  audio frequency and message. CQ calls are green; a message near the frequency you are tuned to is yellow. The PC
  clock must be accurate to within about a second; turn on Windows time sync. Sensitivity is about −20 dB (FT8),
  a few dB less than WSJT-X, because the console does not use a-priori decoding or signal subtraction. The console
  does not transmit FT8; use WSJT-X through rigctl for that.

### OmniRig
1. In OmniRig, set RIG1 (or RIG2) to **FT-847** with the right COM port and baud rate. Do not use *FT-847PST*: it also
   polls the satellite VFOs, which the radio does not answer outside SAT mode, so OmniRig keeps losing the connection.
2. In **Console → Settings → Connection**, choose *Via OmniRig*, and untick **Simulate the radio**.
3. Set the logger to use the same OmniRig rig. No other program may open the COM port directly.

### Known limitations of the FT-847 CAT protocol
CAT has no control of filters, DSP, AGC or the attenuator. On transmit the radio reports one meter value (PO or ALC,
chosen in its menu #24); the documented commands do not include an SWR reading. The PO scale in watts (0–100 W, linear) is approximate. The S-meter scale is approximate (calibration from
Hamlib). The CTCSS codes come from the Hamlib table and have not yet been confirmed on a real radio.

---

## Polski

### Co potrafi
- **Sterowanie FT-847 przez CAT** (binarny protokół radia z 5-bajtowymi komendami, 4800/9600/57600 bd, 8N2):
  częstotliwość, mod (z wariantami wąskimi), PTT, przyciski pasm pamiętające ostatnią częstotliwość, kroki
  strojenia, pamięci.
- **Analogowy miernik ze wskazówką**: pokazuje skalę S przy odbiorze, a PO przy nadawaniu.
- **Wyświetlacz częstotliwości** w stylu wyświetlacza segmentowego. Kółko myszy nad cyfrą stroi tę cyfrę, a dwuklik
  pozwala wpisać częstotliwość.
- **PTT z programu** z limitem czasu nadawania (TOT). Program wykrywa też PTT wciśnięte na mikrofonie albo pedale.
- **Przycisk STROJENIE**: nośna AM przez 5 sekund do strojenia tunera, potem powrót do poprzedniego modu.
  Ponowne kliknięcie albo zmiana częstotliwości lub modu przerywa strojenie.
- **Przełącznik PO / ALC** obok miernika. Zmienia opis skali przy nadawaniu; ustaw go zgodnie z menu nr 24 w radiu.
- **Waterfall i widmo z publicznego KiwiSDR**, które idą za VFO radia. Kliknięcie w sygnał stroi radio.
- **Dekoder pod wodospadem: CW, RTTY, FT8 i FT4** (nowość w 0.1.4). Kliknij transmisję na wodospadzie i włącz
  DEKODER. **AUTO** sam wybiera emisję: FT8/FT4 po częstotliwości, a RTTY i CW po widmie (gdy radio jest w CW i nie
  ma pary tonów RTTY, zakłada CW). Emisję można też wybrać ręcznie. **CZYŚĆ** czyści okno. Zielone przerywane kreski na wodospadzie pokazują,
  czego słucha dekoder. Szczegóły niżej.
- **Lista odbiorników SDR według krajów**: około 850 publicznych odbiorników KiwiSDR. Kraj ustalany jest z pozycji
  GPS odbiornika. Lista pokazuje użytkowników, SNR, antenę i odległość od Twojego lokatora. Domyślnie widać tylko
  odbiorniki, które wpuszczają programy.
- **Lista przemienników** z importem z CSV i Excela, z automatycznym rozpoznawaniem kolumn (także CSV z CHIRP).
  Dwuklik ustawia częstotliwość, FM, kierunek i wielkość przesunięcia oraz ton CTCSS.
- **Serwer rigctl** (Hamlib NET rigctl) na `127.0.0.1:4532`, żeby WSJT-X albo logger mogły korzystać z radia razem
  z konsolą.
- **OmniRig** (Windows): konsola może łączyć się z radiem przez OmniRig, więc logger korzystający z OmniRig działa
  równocześnie. Nowość w 0.1.2, jeszcze niepotwierdzona na prawdziwym radiu.
- **Języki:** polski i angielski (Ustawienia → Język).
- **Symulator radia** do testów bez sprzętu.

### Uruchomienie
- **Exe dla Windows:** pobierz `FT847Console.exe` z zakładki [Releases](https://github.com/ivanoszka/ft847-console/releases) i uruchom. Ustawienia zapisują się
  w `config.json` obok exe.
- **Ze źródeł:** Python 3.11+, polecenia `pip install -r requirements.txt` i `python main.py`.
- **Budowanie exe:** `pip install pyinstaller`, a potem `python build.py`. Wynik to `dist/FT847Console.exe`.

### Dekoder (CW / RTTY / FT8 / FT4)
![Dekoder](docs/decoder-pl.png)

- **Źródło dźwięku** (Konsola → Ustawienia → Dekoder):
  - *KiwiSDR*: konsola otwiera drugi kanał (audio) na tym samym KiwiSDR. Nie trzeba kabli, ale dekodowane jest to,
    co słyszy zdalny odbiornik, a nie Twoje radio. Dźwięk dołącza do sesji wodospadu (jak w przeglądarce), więc działa
    też na odbiornikach, które pozwalają tylko na jedno połączenie z adresu.
  - *Karta dźwiękowa*: wyjście audio FT-847 (np. gniazdo DATA albo słuchawkowe) podłącz do karty dźwiękowej PC albo
    interfejsu typu SignaLink. W ustawieniach podaj wysokość tonu CW radia, żeby dekoder szukał CW tam, gdzie radio je
    stawia. Jeszcze niesprawdzone z prawdziwym radiem.
  - *Symulacja*: sztuczne sygnały do wypróbowania dekodera bez odbiornika.
- **CW**: znajduje najsilniejszy ton przy wybranej częstotliwości i za nim idzie. Szybkość mierzy sam (ok. 5–50 WPM).
  Równe CW z klucza elektronicznego czyta dobrze; słabe, z fadingiem albo z ręcznego klucza — z błędami.
- **RTTY**: znajduje parę tonów i sam wykrywa odwróconą polaryzację. W AUTO dobiera też przesuw (170, 450 albo 850 Hz)
  i typową dla niego szybkość; w trybie RTTY wybierasz je sam: 45,45 Bd / 170 Hz dla krótkofalowców, 50 Bd / 450 Hz
  dla pogodowego DWD (4583, 7646, 10100,8 kHz — dobre do testów).
- **FT8 / FT4**: dekoduje całe podpasmo 3 kHz co 15 s (FT8) albo 7,5 s (FT4), jak WSJT-X: czas, SNR, DT,
  częstotliwość audio i treść. Wywołania CQ są zielone, a wiadomość przy częstotliwości, na której stoisz — żółta.
  Zegar PC musi być dokładny do ok. sekundy; włącz synchronizację czasu w Windows. Czułość to ok. −20 dB (FT8), kilka
  dB mniej niż WSJT-X, bo konsola nie używa dekodowania z wiedzą a priori ani odejmowania sygnałów. Konsola nie nadaje
  FT8 — do tego użyj WSJT-X przez rigctl.

### KiwiSDR — zasady
Właściciel każdego KiwiSDR decyduje, ile kanałów udostępnia programom innym niż przeglądarka (`ext_api`).
Niektóre odbiorniki wpuszczają tylko przeglądarkę i zamykają połączenie programu po około 10 s. Konsola szanuje to
ustawienie. W oknie wyboru wybieraj odbiorniki oznaczone jako wpuszczające programy.

### OmniRig
1. W OmniRig ustaw dla RIG1 (albo RIG2) radio **FT-847**, właściwy port COM i prędkość. Nie wybieraj *FT-847PST*: pyta
   też o VFO satelitarne, na które radio poza trybem SAT nie odpowiada, więc OmniRig co chwilę traci łączność.
2. W **Konsola → Ustawienia → Połączenie** wybierz *Przez OmniRig* i odznacz **Symulacja radia**.
3. W loggerze wybierz ten sam RIG w OmniRig. Żaden program nie może wtedy otwierać portu COM bezpośrednio.

### Ograniczenia CAT w FT-847
Przez CAT nie da się sterować filtrami, DSP, AGC ani tłumikiem. Przy nadawaniu radio podaje jedną wartość (PO albo
ALC, zależnie od menu nr 24); udokumentowane komendy nie obejmują odczytu SWR. Skala S jest przybliżona (kalibracja z Hamlib), podobnie jak moc w watach (liniowo 0–100 W).
Kody CTCSS pochodzą z tabeli Hamlib i nie zostały jeszcze potwierdzone na prawdziwym radiu.

![Repeaters](docs/repeaters-pl.png)
![Transmit](docs/transmit-pl.png)
![SDR picker](docs/sdr-picker-en.png)

---

## Files / Pliki
| File | What it does |
|---|---|
| `main.py` | User interface (PySide6 / pyqtgraph) |
| `cat.py` | FT-847 CAT protocol and the polling thread |
| `omnirig.py` | Connection to the radio through OmniRig (COM) |
| `kiwi.py` | KiwiSDR waterfall and audio client (WebSocket) and a simulated waterfall |
| `decoder.py` | Decoder engine: audio source, mode choice (AUTO), FT time slots |
| `ftx.py`, `ft8const.py` | FT8 / FT4 encoder and decoder (LDPC, CRC, message unpacking) and protocol tables |
| `textmodes.py` | CW and RTTY decoders, RTTY/CW recognition |
| `audio.py` | Sound card input and simulated decoder audio |
| `sdrlist.py` | Public KiwiSDR list grouped by country |
| `repeaters.py` | CSV / Excel repeater import |
| `rigctl.py` | Hamlib rigctld-compatible server |
| `i18n.py` | Translations (PL / EN) |
| `sim.py` | FT-847 simulator |
| `countries.json` | Simplified country borders (Natural Earth, public domain) |
| `build.py` | Builds the single-file exe (PyInstaller) |

## Credits
- Country borders: [Natural Earth](https://www.naturalearthdata.com/) (public domain).
- KiwiSDR receiver list: rx.linkfanel.net. KiwiSDR protocol behaviour checked against
  [kiwiclient](https://github.com/jks-prv/kiwiclient).
- OmniRig by Alex Shovkoplyas, VE3NEA: [dxatlas.com/omnirig](https://dxatlas.com/omnirig/).
- FT-847 CAT command and CTCSS tables cross-checked with [Hamlib](https://github.com/Hamlib/Hamlib).
- FT8 / FT4: protocol by K1JT, K9AN and G4WJS ([WSJT-X](https://wsjt.sourceforge.io/)). The LDPC tables in
  `ft8const.py` and the decoding approach come from [ft8_lib](https://github.com/kgoba/ft8_lib) by Kārlis Goba
  (MIT License, see [THIRD_PARTY.md](THIRD_PARTY.md)). The decoder itself is a new Python implementation.
- Test signals: the DWD (Deutscher Wetterdienst) RTTY weather broadcasts.
- Not affiliated with or endorsed by Yaesu or KiwiSDR. Yaesu and FT-847 are trademarks of their owners.

## License
MIT. See [LICENSE](LICENSE).
