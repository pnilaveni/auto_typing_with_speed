# PyInstaller spec for AutoType Express.  Build with:  python scripts/build.py
#
# Design choices (see docs/ANTIVIRUS-AND-SIGNING.md):
# * One-folder ("onedir") by default: no self-extraction into %TEMP% at every launch, faster
#   start-up, and every DLL is visible on disk. Set AUTOTYPE_ONEFILE=1 for a one-file build.
# * No UPX compression, no obfuscation, no encryption of the bundled bytecode.
# * Runs as the invoking user (asInvoker): no administrator rights are requested.
# * Full Windows version resource and an application icon.
# ruff: noqa
import os
from pathlib import Path

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"
ICON = SRC / "autotype_express" / "assets" / "icon.ico"
VERSION_FILE = Path(os.environ.get("AUTOTYPE_BUILD_DIR") or ROOT / "build") / "version_info.txt"
ONEFILE = os.environ.get("AUTOTYPE_ONEFILE") == "1"
NAME = "AutoTypeExpress"

# Modules that PyInstaller might otherwise pull in but the app never uses.
EXCLUDES = [
    "tkinter", "_tkinter", "unittest", "pydoc", "doctest", "pdb", "test",
    "xmlrpc", "ftplib", "imaplib", "smtplib", "poplib", "nntplib", "telnetlib", "http.server",
    "sqlite3", "lib2to3", "pip", "setuptools", "wheel", "distutils",
    # No networking: keeps OpenSSL and socket code out of an offline desktop tool.
    "ssl", "_ssl", "_hashlib", "http.client", "urllib.request", "logging.handlers",
    "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtOpenGL",
    "PySide6.QtWebEngineCore", "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtDBus",
]

a = Analysis(
    [str(SRC / "autotype_express" / "__main__.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=[(str(SRC / "autotype_express" / "assets"), "autotype_express/assets")],
    hiddenimports=["PySide6.QtSvg"],
    hookspath=[],
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=1,
)

# Drop Qt plugins/translations the app does not need (smaller, fewer binaries to scan).
_KEEP_PLUGIN_DIRS = ("platforms", "styles", "imageformats", "iconengines")
_DROP_IMAGEFORMATS = ("qtiff", "qwebp", "qicns", "qtga", "qwbmp", "qpdf")


def _wanted(dest: str) -> bool:
    d = "/" + dest.replace("\\", "/").lower()
    if "/translations/" in d or d.endswith(".qm"):
        return False
    if "/pyside6/plugins/" in d or "/qt6/plugins/" in d:
        sub = d.split("/plugins/", 1)[1].split("/", 1)[0]
        if sub not in _KEEP_PLUGIN_DIRS:
            return False
        if sub == "platforms" and not any(p in d for p in ("qwindows", "qoffscreen")):
            return False
        if sub == "imageformats" and any(p in d for p in _DROP_IMAGEFORMATS):
            return False
    # Software OpenGL renderer and the Qt 3D/QML runtimes are not used by this widgets app.
    if any(x in d for x in ("opengl32sw.dll", "qt6quick", "qt6qml", "qt6pdf", "qt6network")):
        return False
    return True


a.binaries = [b for b in a.binaries if _wanted(b[0])]
a.datas = [d for d in a.datas if _wanted(d[0])]

pyz = PYZ(a.pure)

exe_kwargs = dict(
    name=NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(ICON),
    version=str(VERSION_FILE),
    uac_admin=False,
    uac_uiaccess=False,
)

if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], runtime_tmpdir=None, **exe_kwargs)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **exe_kwargs)
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=NAME)
