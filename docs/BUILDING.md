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

Real-keystroke tests type into a test window of their own. Run them on an unlocked desktop and do
not touch the mouse or keyboard while they run:

```powershell
$env:AUTOTYPE_INTEGRATION = "1"; python -m pytest -m integration
```

## Building the Windows executable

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
  byte-identical executables and ZIPs (verified with three clean builds).
- A **different commit** produces different bytes even if the application code is unchanged,
  because the commit time is embedded as the build timestamp.
- A **different machine or Python installation** (for example the GitHub-hosted runner compared
  with a local python.org install of the same version) can produce different bytes, because the
  bundled Python runtime files are not identical.

The official downloads are therefore the files built by the release workflow. Check them against
`SHA256SUMS.txt` and the build-provenance attestation rather than against a local build.

To update dependencies, edit `requirements/*.in` and regenerate the lock files on Windows:

```powershell
cd requirements
foreach ($f in "runtime","build","dev") { pip-compile --generate-hashes --allow-unsafe --strip-extras -o "$f.txt" "$f.in" }
```

### Icon and screenshots

```powershell
python scripts/make_icon.py          # regenerates assets/icon.ico, icon.png, icon.svg
python scripts/screenshots.py        # regenerates docs/images/*.png (no keystrokes are sent)
```

## Releasing

1. Update `__version__` in `src/autotype_express/_meta.py` and add a section to `CHANGELOG.md`.
2. Merge to `main` and wait for CI to pass.
3. Tag and push: `git tag v2.0.0` then `git push origin v2.0.0`.

The **Release** workflow checks that the tag matches the version, runs the tests, builds,
signs (only if signing is configured, see [ANTIVIRUS-AND-SIGNING.md](ANTIVIRUS-AND-SIGNING.md)),
self-tests the final binaries, packages, scans with Defender, attests build provenance and
publishes the GitHub Release with the ZIP, the portable EXE and `SHA256SUMS.txt`.

Executables are never committed to the repository.
