"""Build the Windows release: PyInstaller one-folder app -> self-test -> ZIP -> SHA-256 sums.

Usage:
    python scripts/build.py              # one-folder build + ZIP (the release artifact)
    python scripts/build.py --onefile    # additionally build a one-file EXE for comparison

Reproducibility: dependencies are pinned with hashes in requirements/*.txt, PYTHONHASHSEED is
fixed and the ZIP uses sorted entries with timestamps from SOURCE_DATE_EPOCH (defaults to the
last git commit time). Rebuilding the same commit in the same environment gives byte-identical
output; other commits or Python installations give different bytes (see docs/BUILDING.md).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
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


def log(msg: str) -> None:
    print(f"[build] {msg}", flush=True)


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
    text = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(filevers={tup}, prodvers={tup}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([
      StringTable('040904B0', [
        StringStruct('CompanyName', {_meta.PUBLISHER!r}),
        StringStruct('FileDescription', {_meta.APP_NAME!r}),
        StringStruct('FileVersion', {VERSION!r}),
        StringStruct('InternalName', {NAME!r}),
        StringStruct('LegalCopyright', {_meta.COPYRIGHT!r}),
        StringStruct('OriginalFilename', {NAME + ".exe"!r}),
        StringStruct('ProductName', {_meta.APP_NAME!r}),
        StringStruct('ProductVersion', {VERSION!r}),
        StringStruct('Comments', {_meta.DESCRIPTION + ". " + _meta.REPO_URL!r})])
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    BUILD.mkdir(parents=True, exist_ok=True)
    path = BUILD / "version_info.txt"
    path.write_text(text, encoding="utf-8")
    return path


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
    return dist / f"{NAME}.exe" if onefile else dist / NAME / f"{NAME}.exe"


def self_test(exe: Path) -> dict[str, object]:
    report = BUILD / f"selftest-{exe.parent.name}.json"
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


def add_docs(folder: Path) -> None:
    shutil.copy2(ROOT / "LICENSE", folder / "LICENSE.txt")
    shutil.copy2(ROOT / "packaging" / "THIRD-PARTY-NOTICES.txt", folder / "THIRD-PARTY-NOTICES.txt")
    (folder / "README.txt").write_text(
        f"{_meta.APP_NAME} {VERSION}\r\n\r\n"
        f"Run {NAME}.exe. Keep all files in this folder together.\r\n"
        f"Documentation, source code and support: {_meta.REPO_URL}\r\n"
        f"Verify downloads with the SHA256SUMS.txt file published with each release.\r\n",
        encoding="utf-8",
        newline="",  # the text already uses CRLF; don't translate it again
    )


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


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build(onefile: bool, skip_self_test: bool) -> dict[str, object]:
    write_version_info()
    DIST.mkdir(parents=True, exist_ok=True)
    exe = run_pyinstaller(onefile=False)
    add_docs(exe.parent)
    results: dict[str, object] = {}
    if not skip_self_test:
        results["onedir"] = self_test(exe)
    if onefile:
        one = run_pyinstaller(onefile=True)
        if not skip_self_test:
            results["onefile"] = self_test(one)
        shutil.copy2(one, DIST / f"{NAME}-{VERSION}-win64-portable.exe")
    return results


def package(epoch: int) -> list[Path]:
    """ZIP the (optionally signed) one-folder build and write SHA256SUMS.txt."""
    folder = DIST / NAME
    exe = folder / f"{NAME}.exe"
    if not exe.exists():
        raise SystemExit(f"{exe} not found - run the build stage first")
    zip_path = DIST / f"{NAME}-{VERSION}-win64.zip"
    make_zip(folder, zip_path, epoch)
    artifacts = [zip_path]
    portable = DIST / f"{NAME}-{VERSION}-win64-portable.exe"
    if portable.exists():
        artifacts.append(portable)
    sums = DIST / "SHA256SUMS.txt"
    lines = [f"{sha256(p)}  {p.name}" for p in artifacts]
    lines.append(f"{sha256(exe)}  {NAME}/{exe.name}")
    # LF line endings so `sha256sum -c` works on Linux/macOS as well as on Windows.
    sums.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    log(sums.read_text(encoding="utf-8"))
    return artifacts


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--onefile", action="store_true", help="also build a one-file EXE")
    parser.add_argument("--skip-self-test", action="store_true")
    parser.add_argument(
        "--stage",
        choices=("all", "build", "package"),
        default="all",
        help="'build' = PyInstaller + self-test; 'package' = ZIP + checksums (sign in between)",
    )
    args = parser.parse_args()
    epoch = source_date_epoch()
    os.environ["SOURCE_DATE_EPOCH"] = str(epoch)

    summary: dict[str, object] = {"version": VERSION, "source_date_epoch": epoch}
    if args.stage in ("all", "build"):
        summary["self_tests"] = build(args.onefile, args.skip_self_test)
        folder = DIST / NAME
        size = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())
        summary["onedir_size_mb"] = round(size / 1e6, 1)
    if args.stage in ("all", "package"):
        artifacts = package(epoch)
        summary["artifacts"] = {p.name: round(p.stat().st_size / 1e6, 1) for p in artifacts}
    BUILD.mkdir(parents=True, exist_ok=True)
    (BUILD / f"build-summary-{args.stage}.json").write_text(json.dumps(summary, indent=2), "utf-8")
    log(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
