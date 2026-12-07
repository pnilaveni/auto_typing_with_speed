# Building and releasing

## Project layout

```
src/autotype_express/
  engine.py           cancellable typing session (background thread, no UI code)
  text.py             line-ending normalisation and keystroke planning (pure Python)
  settings.py         settings and presets (JSON in %APPDATA%)
  platform/win32.py   SendInput keyboard, focus tracking, RegisterHotKey global hotkeys
  ui/                 Qt main window, theme, icons, thread-safe signal bridge
  app.py              entry point: logging, crash handler, single instance, --self-test
packaging/            PyInstaller spec and third-party notices
scripts/              build, icon, screenshot, release-notes and Defender-scan helpers
tests/                unit, UI and (opt-in) real-keystroke integration tests
requirements/         hash-pinned dependency sets (runtime, build, dev)
```

The typing engine reports progress through a listener interface on its worker thread. The UI
wraps it in a `QObject` whose signals are delivered to the GUI thread, so widgets are never touched
from a background thread. Stop, pause and focus checks happen before every keystroke and during
every wait (in slices of at most 50 ms).

## Development setup

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --require-hashes -r requirements/dev.txt
$env:PYTHONPATH = "src"
```

## Checks (the same as CI)

```powershell
ruff format --check src tests scripts
ruff check src tests scripts
mypy
bandit -c pyproject.toml -r src -q
pip-audit --require-hashes -r requirements/runtime.txt
python -m pytest -m "not integration"
```

On macOS and Linux, activate with `source .venv/bin/activate` and run `export PYTHONPATH=src`.
Type-check every platform from any OS with `mypy --platform win32`, `--platform darwin` and
`--platform linux` (CI runs all three).

Real-keystroke tests type into a test window of their own. Run them on an unlocked desktop and do
not touch the mouse or keyboard while they run:

```powershell
$env:AUTOTYPE_INTEGRATION = "1"; python -m pytest -m integration
```

On Linux they need an X11 session or Xvfb (`xvfb-run -a python -m pytest -m integration`); on
macOS the terminal running them needs the Accessibility permission, otherwise they are skipped.

## Building the executables

Each platform is built natively on that platform; there is no cross-compiling. The same command
works everywhere:

```sh
python -m pip install --require-hashes -r requirements/build.txt
python scripts/build.py
```

| Platform | Output in `dist/` |
| --- | --- |
| Windows | `AutoTypeExpress/`, `AutoTypeExpress-<v>-win64.zip`, with `--onefile` also `-win64-portable.exe` |
| macOS | `AutoType Express.app`, `AutoTypeExpress-<v>-macos-<arm64/x86_64>.dmg` (built for the Mac's own architecture) |
| Linux | `AutoTypeExpress/` (with `.desktop` file and `install.sh`), `AutoTypeExpress-<v>-linux-x86_64.tar.gz`, and the `.AppImage` when `APPIMAGETOOL` points to appimagetool (`APPIMAGE_RUNTIME` optionally to a pinned type2 runtime) |

All platforms also write `SHA256SUMS.txt`. `--stage build` and `--stage package` split the
build so binaries can be signed in between. On Linux, build on the oldest distribution you want
to support (CI uses Ubuntu 22.04) and install `libxcb-cursor0` first so it is bundled.
`--gui-smoke-test SECONDS [--screenshot FILE]` opens the real window, checks it and exits; CI
runs it on every platform. See [PLATFORMS.md](PLATFORMS.md) for macOS signing and notarization.

### Windows details

```powershell
python -m pip install --require-hashes -r requirements/build.txt
python scripts/build.py --onefile
```

Output in `dist/`:

- `AutoTypeExpress/` – the one-folder application
- `AutoTypeExpress-<version>-win64.zip` – the release ZIP of that folder
- `AutoTypeExpress-<version>-win64-portable.exe` – the one-file build (with `--onefile`)
- `SHA256SUMS.txt`

Every build runs the packaged executable with `--self-test` (headless) and fails if it does not
pass. If the project lives in OneDrive or Dropbox, sync can lock files mid-build; set
`AUTOTYPE_BUILD_DIR` and `AUTOTYPE_DIST_DIR` to folders outside the synced location.

### Reproducibility

Dependencies are installed from `requirements/*.txt` with `--require-hashes`, `PYTHONHASHSEED` is
fixed and ZIP timestamps come from `SOURCE_DATE_EPOCH` (the last commit time).

What this guarantees, and what it does not:

- Rebuilding the **same commit on the same machine with the same Python installation** produces
  byte-identical executables and ZIPs (verified with three clean builds on Windows). Linux
  `tar.gz` archives use the same rules (sorted entries, fixed owner, `SOURCE_DATE_EPOCH`
  timestamps). macOS disk images are not byte-reproducible: `hdiutil` embeds its own metadata.
- A **different commit** produces different bytes even if the application code is unchanged,
  because the commit time is embedded as the build timestamp.
- A **different machine or Python installation** (for example the GitHub-hosted runner compared
  with a local python.org install of the same version) can produce different bytes, because the
  bundled Python runtime files are not identical.

The official downloads are therefore the files built by the release workflow. Check them against
`SHA256SUMS.txt` and the build-provenance attestation rather than against a local build.

The lock files are universal: one file covers Windows, macOS and Linux, with platform-only
packages (PyObjC, python-xlib) marked by environment markers. To update dependencies, edit
`requirements/*.in` and regenerate them with [uv](https://docs.astral.sh/uv/):

```sh
cd requirements
for f in runtime build dev; do
  uv pip compile --universal --generate-hashes --python-version 3.14 --no-header --emit-index-url -o "$f.txt" "$f.in"
done
```

### Icon and screenshots

```powershell
python scripts/make_icon.py          # regenerates assets/icon.ico, icon.icns, icon.png, icon.svg
python scripts/screenshots.py        # regenerates docs/images/*.png (no keystrokes are sent)
```

## Releasing

1. Update `__version__` in `src/autotype_express/_meta.py` and add a section to `CHANGELOG.md`.
2. Merge to `main` and wait for CI to pass.
3. Tag and push: `git tag v2.0.0` then `git push origin v2.0.0`.

The **Release** workflow checks that the tag matches the version and runs the tests. It then
builds natively on Windows, macOS (arm64 and Intel) and Linux. Windows binaries are
Authenticode-signed and macOS apps are Developer ID-signed and notarized, each only if
configured (see [ANTIVIRUS-AND-SIGNING.md](ANTIVIRUS-AND-SIGNING.md) and
[PLATFORMS.md](PLATFORMS.md)). The workflow self-tests and packages every build, then writes
one `SHA256SUMS.txt` for all files. It attests build provenance and publishes the GitHub
Release, whose notes state the signing status of each platform.

Executables are never committed to the repository.
