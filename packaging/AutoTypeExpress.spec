# PyInstaller spec for AutoType Express.  Build with:  python scripts/build.py
#
# One spec for all three platforms; each build runs natively on its own OS (no cross-compiling).
#
# Design choices (see docs/ANTIVIRUS-AND-SIGNING.md and docs/PLATFORMS.md):
# * One-folder ("onedir") by default: no self-extraction into a temp folder at every launch,
#   faster start-up, and every library is visible on disk. On Windows, AUTOTYPE_ONEFILE=1 adds a
#   one-file build. On macOS the folder is wrapped in "AutoType Express.app".
# * No UPX compression, no obfuscation, no encryption of the bundled bytecode.
# * Windows: runs as the invoking user (asInvoker), full version resource and icon.
# ruff: noqa
import os
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"
ASSETS = SRC / "autotype_express" / "assets"
IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
VERSION_FILE = Path(os.environ.get("AUTOTYPE_BUILD_DIR") or ROOT / "build") / "version_info.txt"
ONEFILE = IS_WIN and os.environ.get("AUTOTYPE_ONEFILE") == "1"
NAME = "AutoTypeExpress"
APP_NAME = "AutoType Express"

sys.path.insert(0, str(SRC))
from autotype_express import _meta  # noqa: E402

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

# Platform back ends are imported lazily; list them so each build contains its own.
if IS_WIN:
    HIDDEN = ["autotype_express.platform.win32"]
elif IS_MAC:
    HIDDEN = ["autotype_express.platform.macos", "Quartz", "ApplicationServices"]
else:
    HIDDEN = ["autotype_express.platform.x11", "Xlib.ext.xtest", "Xlib.XK"]

a = Analysis(
    [str(SRC / "autotype_express" / "__main__.py")],
    pathex=[str(SRC)],
    binaries=[],
    datas=[(str(ASSETS), "autotype_express/assets")],
    hiddenimports=["PySide6.QtSvg", "autotype_express.platform.hotkeys", *HIDDEN],
    hookspath=[],
    runtime_hooks=[],
    excludes=EXCLUDES,
    noarchive=False,
    optimize=1,
)

# Drop Qt plugins/translations the app does not need (smaller, fewer binaries to scan).
_KEEP_PLUGIN_DIRS = ("platforms", "styles", "imageformats", "iconengines")
if not IS_WIN and not IS_MAC:
    # Linux: input-method plugins (IBus, Fcitx...) are needed to type CJK text into the editor.
    _KEEP_PLUGIN_DIRS += ("platforminputcontexts", "xcbglintegrations")
_PLATFORM_PLUGINS = {
    "win32": ("qwindows", "qoffscreen"),
    "darwin": ("qcocoa", "qoffscreen"),
}.get(sys.platform, ("qxcb", "qoffscreen"))
_DROP_IMAGEFORMATS = ("qtiff", "qwebp", "qicns", "qtga", "qwbmp", "qpdf")
# Each platform only needs its own icon format.
_OTHER_ICONS = {"win32": ("icon.icns",), "darwin": ("icon.ico",)}.get(
    sys.platform, ("icon.ico", "icon.icns")
)


def _wanted(dest: str) -> bool:
    d = "/" + dest.replace("\\", "/").lower()
    if "/translations/" in d or d.endswith(".qm"):
        return False
    if "/autotype_express/assets/" in d and d.rsplit("/", 1)[-1] in _OTHER_ICONS:
        return False
    if "/pyside6/plugins/" in d or "/qt6/plugins/" in d or "/qt/plugins/" in d:
        sub = d.split("/plugins/", 1)[1].split("/", 1)[0]
        if sub not in _KEEP_PLUGIN_DIRS:
            return False
        if sub == "platforms" and not any(p in d for p in _PLATFORM_PLUGINS):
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
)
if IS_WIN:
    exe_kwargs.update(
        icon=str(ASSETS / "icon.ico"),
        version=str(VERSION_FILE),
        uac_admin=False,
        uac_uiaccess=False,
    )
elif IS_MAC:
    exe_kwargs.update(
        icon=str(ASSETS / "icon.icns"),
        argv_emulation=False,
        # Signing happens in CI (Developer ID when configured, otherwise ad hoc).
        codesign_identity=os.environ.get("AUTOTYPE_CODESIGN_IDENTITY") or None,
        entitlements_file=os.environ.get("AUTOTYPE_ENTITLEMENTS") or None,
    )

if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], runtime_tmpdir=None, **exe_kwargs)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **exe_kwargs)
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name=NAME)
    if IS_MAC:
        app = BUNDLE(
            coll,
            name=f"{APP_NAME}.app",
            icon=str(ASSETS / "icon.icns"),
            bundle_identifier="com.clientsdemos.autotypeexpress",
            version=_meta.__version__,
            info_plist={
                "CFBundleName": APP_NAME,
                "CFBundleDisplayName": APP_NAME,
                "CFBundleShortVersionString": _meta.__version__,
                "CFBundleVersion": _meta.__version__,
                "NSHumanReadableCopyright": _meta.COPYRIGHT,
                "CFBundleGetInfoString": (
                    f"{APP_NAME} {_meta.__version__} - {_meta.TAGLINE}. {_meta.COPYRIGHT_OWNER}."
                ),
                "NSHighResolutionCapable": True,
                "LSApplicationCategoryType": "public.app-category.productivity",
                "LSMinimumSystemVersion": "13.0",
            },
        )
