"""Buduje dist/FT847Console.exe (jeden plik). Uruchom: python build.py"""
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(HERE, "dist")  # python build.py [folder]
os.chdir(HERE)
BUILD = os.path.join(HERE, "build")
os.makedirs(BUILD, exist_ok=True)

version = re.search(r'VERSION = "([^"]+)"', open("main.py", encoding="utf-8").read()).group(1)
nums = [int(x) for x in re.findall(r"\d+", version)[:3]] + [0]
nums += [0] * (4 - len(nums))

# ikona .ico z tej samej grafiki co w programie
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
import main  # noqa: E402

ico = os.path.join(BUILD, "app.ico")
main.make_icon().pixmap(256).save(ico, "ICO")

vfile = os.path.join(BUILD, "version_info.txt")
with open(vfile, "w", encoding="utf-8") as f:
    f.write(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={tuple(nums)}, prodvers={tuple(nums)}, mask=0x3f, flags=0x2, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('041504B0', [
      StringStruct('FileDescription', 'FT-847 Console (wersja alfa)'),
      StringStruct('ProductName', 'FT-847 Console'),
      StringStruct('ProductVersion', '{version}'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('OriginalFilename', 'FT847Console.exe')])]),
    VarFileInfo([VarStruct('Translation', [0x0415, 1200])])]
)
""")

cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
       "--name", "FT847Console", "--icon", ico, "--version-file", vfile,
       "--workpath", os.path.join(BUILD, "work"), "--specpath", BUILD, "--distpath", DIST]
for m in ("tkinter", "matplotlib", "scipy", "IPython", "PyQt5", "PyQt6", "OpenGL", "pyqtgraph.opengl",
          "pyqtgraph.examples", "pyqtgraph.jupyter", "cupy", "numba", "h5py", "pandas"):
    cmd += ["--exclude-module", m]
cmd += ["--add-data", os.path.join(HERE, "countries.json") + os.pathsep + "."]
cmd.append("main.py")
subprocess.check_call(cmd)

# obecne ustawienia (port COM, KiwiSDR, przemienniki) obok exe, jeśli jeszcze ich tam nie ma
dst = os.path.join(DIST, "config.json")
if os.path.exists("config.json") and not os.path.exists(dst) and DIST == os.path.join(HERE, "dist"):
    shutil.copy("config.json", dst)
exe = os.path.join(DIST, "FT847Console.exe")
print(f"\nGotowe: {exe}  ({os.path.getsize(exe) / 1e6:.0f} MB), wersja {version}")
