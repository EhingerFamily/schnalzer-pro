# -*- mode: python -*-
"""Bauplan für SchnalzerPro.exe (eine einzige Datei).

Vorher ``python packaging/make_splash.py build/splash.png`` ausführen, dann
``pyinstaller --noconfirm --clean packaging/SchnalzerPro.spec``.
"""

import os
import sys

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

sys.path.insert(0, SPECPATH)
from splash_words import WordSplash  # noqa: E402

sf_datas, sf_binaries, sf_hidden = collect_all("_soundfile_data")

a = Analysis(
    [os.path.join(SPECPATH, "schnalzer_pro.py")],
    binaries=sf_binaries,
    datas=collect_data_files("pyqtgraph") + collect_data_files("schnalzer") + sf_datas,
    hiddenimports=collect_submodules("schnalzer") + sf_hidden + ["PySide6.QtMultimedia"],
)
pyz = PYZ(a.pure)
splash = WordSplash(
    os.path.join(SPECPATH, "..", "build", "splash.png"),
    binaries=a.binaries,
    datas=a.datas,
)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, splash, splash.binaries,
    name="SchnalzerPro",
    console=False,
    upx=False,
)
