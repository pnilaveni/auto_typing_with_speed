"""Build the native release for the current OS: PyInstaller -> self-test -> package -> SHA-256.

Usage:
    python scripts/build.py              # build + package for this OS
    python scripts/build.py --onefile    # Windows: also build a one-file EXE for comparison
    python scripts/build.py --stage build|package   # sign between the two stages in CI

Outputs in dist/ (always built natively, never cross-compiled):
    Windows  AutoTypeExpress-<v>-win64.zip (+ -win64-portable.exe with --onefile)
    macOS    AutoTypeExpress-<v>-macos-<arch>.dmg  (contains "AutoType Express.app")
    Linux    AutoTypeExpress-<v>-linux-<arch>.tar.gz and, when appimagetool is available
             (APPIMAGETOOL=path), AutoTypeExpress-<v>-linux-<arch>.AppImage
    SHA256SUMS.txt for the files above.

Reproducibility: dependencies are pinned with hashes in requirements/*.txt, PYTHONHASHSEED is
fixed and archives use sorted entries with timestamps from SOURCE_DATE_EPOCH (defaults to the
last git commit time). Rebuilding the same commit in the same environment gives byte-identical
Windows and Linux archives; other commits or Python installations give different bytes (see
docs/BUILDING.md). macOS disk images are not byte-reproducible (hdiutil embeds metadata).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from autotype_express import _meta  # noqa: E402

# Output folders can be moved out of synced folders (OneDrive/Dropbox lock files mid-build).
BUILD = Path(os.environ.get("AUTOTYPE_BUILD_DIR") or ROOT / "build")
DIST = Path(os.environ.get("AUTOTYPE_DIST_DIR") or ROOT / "dist")
SPEC = ROOT / "packaging" / "AutoTypeExpress.spec"
NAME = _meta.EXE_NAME
VERSION = _meta.__version__
APP_BUNDLE = f"{_meta.APP_NAME}.app"
IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
DESKTOP_ID = "autotype-express"


def log(msg: str) -> None:
    print(f"[build] {msg}", flush=True)


def arch() -> str:
    machine = platform.machine().lower()
    return {"amd64": "x86_64", "x64": "x86_64", "aarch64": "arm64"}.get(machine, machine)


def platform_tag() -> str:
    if IS_WIN:
        return "win64"
    return f"{'macos' if IS_MAC else 'linux'}-{arch()}"


def source_date_epoch() -> int:
    if os.environ.get("SOURCE_DATE_EPOCH"):
        return int(os.environ["SOURCE_DATE_EPOCH"])
    try:
        out = subprocess.run(
            ["git", "log", "-1", "--format=%ct"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return int(out.stdout.strip())
    except (OSError, subprocess.CalledProcessError, ValueError):
        return 315532800  # 1980-01-01, the earliest ZIP timestamp


def write_version_info() -> Path:
    parts = [int(p) for p in VERSION.split(".")] + [0]
    tup = tuple(parts[:4])
    comments = f"{_meta.MARKETING_TAGLINE} {_meta.PUBLISHER_URL} | {_meta.REPO_URL}"
    text = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(filevers={tup}, prodvers={tup}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
        StringStruct('CompanyName', {_meta.PUBLISHER!r}),
        StringStruct('FileDescription', {_meta.APP_NAME + " - " + _meta.TAGLINE!r}),
        StringStruct('FileVersion', {VERSION!r}),
        StringStruct('InternalName', {NAME!r}),
        StringStruct('LegalCopyright', {_meta.COPYRIGHT!r}),
        StringStruct('OriginalFilename', {NAME + ".exe"!r}),
        StringStruct('ProductName', {_meta.APP_NAME!r}),
        StringStruct('ProductVersion', {VERSION!r}),
        StringStruct('Comments', {comments!r})])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    BUILD.mkdir(parents=True, exist_ok=True)
    path = BUILD / "version_info.txt"
    path.write_text(text, encoding="utf-8")
    return path


# ----------------------------------------------------------------------------- locations
def app_folder() -> Path:
    """The folder that is shipped: the one-folder build, or the .app bundle on macOS."""
    return DIST / APP_BUNDLE if IS_MAC else DIST / NAME


def main_executable() -> Path:
    if IS_MAC:
        return app_folder() / "Contents" / "MacOS" / NAME
    return app_folder() / (f"{NAME}.exe" if IS_WIN else NAME)


# --------------------------------------------------------------------------------- build
def run_pyinstaller(onefile: bool) -> Path:
    env = {**os.environ, "PYTHONHASHSEED": "0"}
    env["AUTOTYPE_ONEFILE"] = "1" if onefile else "0"
    work = BUILD / ("pyi-onefile" if onefile else "pyi-onedir")
    dist = BUILD / "onefile" if onefile else DIST
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--log-level=WARN",
        f"--workpath={work}",
        f"--distpath={dist}",
        str(SPEC),
    ]
    log(" ".join(cmd[2:]))
    subprocess.run(cmd, cwd=ROOT, env=env, check=True)
    if onefile:
        return dist / f"{NAME}.exe"
    if IS_MAC:
        # BUNDLE leaves the plain one-folder build next to the .app; ship only the .app.
        shutil.rmtree(DIST / NAME, ignore_errors=True)
    return main_executable()


def self_test(exe: Path) -> dict[str, object]:
    label = exe.parent.name if not IS_MAC else "app"
    report = BUILD / f"selftest-{label}.json"
    report.unlink(missing_ok=True)
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen"}
    started = time.perf_counter()
    proc = subprocess.run(
        [str(exe), "--self-test", "--self-test-report", str(report)],
        env=env,
        timeout=180,
        check=False,
    )
    elapsed = time.perf_counter() - started
    data = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
    data["exit_code"] = proc.returncode
    data["wall_seconds"] = round(elapsed, 2)
    if proc.returncode != 0 or not data.get("passed"):
        raise SystemExit(f"Self-test of {exe} failed: {data}")
    log(f"self-test passed for {exe.name} in {elapsed:.1f}s")
    return data


def readme_text() -> str:
    if IS_WIN:
        run = f"Run {NAME}.exe. Keep all files in this folder together."
    elif IS_MAC:
        run = (
            f"Drag {APP_BUNDLE} to Applications and open it. macOS asks for the Accessibility "
            "permission the first time you press Start (System Settings > Privacy & Security > "
            "Accessibility)."
        )
    else:
        run = (
            f"Run ./{NAME} (keep all files in this folder together), or run ./install.sh to add "
            "AutoType Express to your applications menu. Typing works in X11 sessions; Wayland "
            "sessions do not allow it."
        )
    lines = [
        f"{_meta.APP_NAME} {VERSION}",
        "",
        run,
        f"Documentation, source code and support: {_meta.REPO_URL}",
        "Verify downloads with the SHA256SUMS.txt file published with each release.",
    ]
    newline = "\r\n" if IS_WIN else "\n"
    return newline.join(lines) + newline


def add_docs(folder: Path) -> None:
    """Licence, notices and a short README next to the application."""
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "LICENSE", folder / "LICENSE.txt")
    shutil.copy2(ROOT / "packaging" / "THIRD-PARTY-NOTICES.txt", folder / "THIRD-PARTY-NOTICES.txt")
    # newline="": the text already has the right line endings for this platform.
    (folder / "README.txt").write_text(readme_text(), encoding="utf-8", newline="")


def desktop_entry(exec_line: str, icon: str) -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={_meta.APP_NAME}\n"
        f"GenericName={_meta.TAGLINE}\n"
        f"Comment={_meta.DESCRIPTION}\n"
        "Keywords=typing;automation;autotype;keyboard;text;\n"
        f"X-AppImage-Version={VERSION}\n"
        f"Exec={exec_line}\n"
        f"Icon={icon}\n"
        "Terminal=false\n"
        "Categories=Utility;\n"
        "StartupWMClass=AutoTypeExpress\n"
    )


INSTALL_SH = """#!/bin/sh
# Adds AutoType Express to the applications menu of the current user (no root needed).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
icons="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/256x256/apps"
mkdir -p "$apps" "$icons"
cp "$here/autotype-express.png" "$icons/autotype-express.png"
sed "s|^Exec=.*|Exec=\\"$here/AutoTypeExpress\\"|" "$here/autotype-express.desktop" \\
    > "$apps/autotype-express.desktop"
echo "Installed. AutoType Express is now in your applications menu."
"""


def add_linux_integration(folder: Path) -> None:
    icon = ROOT / "src" / "autotype_express" / "assets" / "icon.png"
    shutil.copy2(icon, folder / f"{DESKTOP_ID}.png")
    (folder / f"{DESKTOP_ID}.desktop").write_text(
        desktop_entry(NAME, DESKTOP_ID), encoding="utf-8", newline="\n"
    )
    script = folder / "install.sh"
    script.write_text(INSTALL_SH, encoding="utf-8", newline="\n")
    script.chmod(0o755)


def build(onefile: bool, skip_self_test: bool) -> dict[str, object]:
    if IS_WIN:
        write_version_info()
    DIST.mkdir(parents=True, exist_ok=True)
    exe = run_pyinstaller(onefile=False)
    if not IS_MAC:  # files inside a .app would break its code signature
        add_docs(exe.parent)
    if not IS_WIN and not IS_MAC:
        add_linux_integration(exe.parent)
    results: dict[str, object] = {}
    if not skip_self_test:
        results["onedir"] = self_test(exe)
    if onefile and IS_WIN:
        one = run_pyinstaller(onefile=True)
        if not skip_self_test:
            results["onefile"] = self_test(one)
        shutil.copy2(one, DIST / f"{NAME}-{VERSION}-win64-portable.exe")
    return results


# ------------------------------------------------------------------------------- package
def make_zip(folder: Path, target: Path, epoch: int) -> None:
    stamp = time.gmtime(max(epoch, 315532800))[:6]
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in files:
            arc = Path(folder.name) / path.relative_to(folder)
            info = zipfile.ZipInfo(arc.as_posix(), date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, path.read_bytes())


def make_tar_gz(folder: Path, target: Path, epoch: int) -> None:
    """Deterministic tar.gz: sorted entries, fixed owner and timestamps, modes kept."""
    paths = sorted([folder, *folder.rglob("*")])
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tar:
        for path in paths:
            info = tar.gettarinfo(
                str(path), arcname=(Path(folder.name) / path.relative_to(folder)).as_posix()
            )
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mtime = epoch
            if info.isfile():
                info.mode = 0o755 if path.stat().st_mode & stat.S_IXUSR else 0o644
                with path.open("rb") as fh:
                    tar.addfile(info, fh)
            else:
                if info.isdir():
                    info.mode = 0o755
                tar.addfile(info)
    with (
        target.open("wb") as out,
        gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=epoch, compresslevel=9) as gz,
    ):
        gz.write(raw.getvalue())


def make_dmg(target: Path) -> None:
    """Disk image with the app, a link to /Applications and the licence files."""
    stage = BUILD / "dmg"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    # ditto keeps the bundle's symlinks, extended attributes and code signature intact.
    subprocess.run(["ditto", str(app_folder()), str(stage / APP_BUNDLE)], check=True)
    (stage / "Applications").symlink_to("/Applications")
    add_docs(stage)
    target.unlink(missing_ok=True)
    subprocess.run(
        [
            "hdiutil", "create", "-volname", f"{_meta.APP_NAME} {VERSION}",
            "-srcfolder", str(stage), "-fs", "HFS+", "-format", "UDZO", "-ov", str(target),
        ],
        check=True,
    )  # fmt: skip


def make_appimage(target: Path) -> bool:
    """AppImage from the one-folder build. Needs APPIMAGETOOL (and optionally APPIMAGE_RUNTIME)."""
    tool = os.environ.get("APPIMAGETOOL")
    if not tool:
        log("APPIMAGETOOL is not set - skipping the AppImage")
        return False
    appdir = BUILD / "AutoTypeExpress.AppDir"
    shutil.rmtree(appdir, ignore_errors=True)
    shutil.copytree(app_folder(), appdir / "usr" / "lib" / NAME, symlinks=True)
    apprun = appdir / "AppRun"
    apprun.write_text(
        '#!/bin/sh\nhere="$(dirname "$(readlink -f "$0")")"\n'
        f'exec "$here/usr/lib/{NAME}/{NAME}" "$@"\n',
        encoding="utf-8",
        newline="\n",
    )
    apprun.chmod(0o755)
    shutil.copy2(app_folder() / f"{DESKTOP_ID}.png", appdir / f"{DESKTOP_ID}.png")
    (appdir / f"{DESKTOP_ID}.desktop").write_text(
        desktop_entry(NAME, DESKTOP_ID), encoding="utf-8", newline="\n"
    )
    cmd = [tool, "--no-appstream"]
    if os.environ.get("APPIMAGE_RUNTIME"):
        cmd += ["--runtime-file", os.environ["APPIMAGE_RUNTIME"]]
    cmd += [str(appdir), str(target)]
    # appimagetool names architectures like the kernel does (x86_64, aarch64).
    env = {**os.environ, "ARCH": {"arm64": "aarch64"}.get(arch(), arch())}
    subprocess.run(cmd, check=True, env=env)
    target.chmod(0o755)
    return True


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def package(epoch: int) -> list[Path]:
    """Archive the (optionally signed) build and write SHA256SUMS.txt."""
    exe = main_executable()
    if not exe.exists():
        raise SystemExit(f"{exe} not found - run the build stage first")
    stem = f"{NAME}-{VERSION}-{platform_tag()}"
    artifacts: list[Path] = []
    if IS_WIN:
        zip_path = DIST / f"{stem}.zip"
        make_zip(app_folder(), zip_path, epoch)
        artifacts.append(zip_path)
        portable = DIST / f"{NAME}-{VERSION}-win64-portable.exe"
        if portable.exists():
            artifacts.append(portable)
    elif IS_MAC:
        dmg = DIST / f"{stem}.dmg"
        make_dmg(dmg)
        artifacts.append(dmg)
    else:
        tar_path = DIST / f"{stem}.tar.gz"
        make_tar_gz(app_folder(), tar_path, epoch)
        artifacts.append(tar_path)
        appimage = DIST / f"{stem}.AppImage"
        if make_appimage(appimage):
            artifacts.append(appimage)
    sums = DIST / "SHA256SUMS.txt"
    lines = [f"{sha256(p)}  {p.name}" for p in artifacts]
    if IS_WIN:
        lines.append(f"{sha256(exe)}  {NAME}/{exe.name}")
    # LF line endings so `sha256sum -c` works on Linux/macOS as well as on Windows.
    sums.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    log(sums.read_text(encoding="utf-8"))
    return artifacts


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--onefile", action="store_true", help="Windows: also build a one-file EXE")
    parser.add_argument("--skip-self-test", action="store_true")
    parser.add_argument(
        "--stage",
        choices=("all", "build", "package"),
        default="all",
        help="'build' = PyInstaller + self-test; 'package' = archive + checksums (sign in between)",
    )
    args = parser.parse_args()
    epoch = source_date_epoch()
    os.environ["SOURCE_DATE_EPOCH"] = str(epoch)

    summary: dict[str, object] = {
        "version": VERSION,
        "platform": platform_tag(),
        "source_date_epoch": epoch,
    }
    if args.stage in ("all", "build"):
        summary["self_tests"] = build(args.onefile, args.skip_self_test)
        size = sum(p.stat().st_size for p in app_folder().rglob("*") if p.is_file())
        summary["app_size_mb"] = round(size / 1e6, 1)
    if args.stage in ("all", "package"):
        artifacts = package(epoch)
        summary["artifacts"] = {p.name: round(p.stat().st_size / 1e6, 1) for p in artifacts}
    BUILD.mkdir(parents=True, exist_ok=True)
    (BUILD / f"build-summary-{args.stage}.json").write_text(json.dumps(summary, indent=2), "utf-8")
    log(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
