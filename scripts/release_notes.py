"""Write GitHub release notes for VERSION from CHANGELOG.md plus download/verification help.

Usage:
    python scripts/release_notes.py 2.0.0 --signed false --macos-notarized false --out notes.md

--signed            Windows executables are Authenticode-signed
--macos-notarized   macOS apps are Developer ID-signed and notarized (otherwise signed ad hoc)
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = "pnilaveni/auto_typing_with_speed"
DOCS = f"https://github.com/{REPO}/blob/main/docs"


def changelog_section(version: str) -> str:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    match = re.search(
        rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", text, flags=re.M | re.S
    )
    if not match:
        raise SystemExit(f"CHANGELOG.md has no section for {version}")
    return match.group(1).strip()


def signing_text(windows_signed: bool, mac_notarized: bool) -> str:
    win = (
        "**Windows:** the executables are Authenticode-signed and timestamped."
        if windows_signed
        else "**Windows: these executables are not code-signed.** Windows SmartScreen may show "
        '"Windows protected your PC" and some antivirus products may warn about or quarantine '
        "unsigned new files. See the antivirus and signing guide before running them."
    )
    mac = (
        "**macOS:** the app is signed with a Developer ID certificate and notarized by Apple."
        if mac_notarized
        else "**macOS: the app is not notarized** (it is only signed ad hoc). Gatekeeper blocks "
        'it on first launch; open it with System Settings > Privacy & Security > "Open Anyway". '
        f"See {DOCS}/PLATFORMS.md."
    )
    linux = "**Linux:** packages are not signed; verify them with the checksums and attestation."
    return "\n\n".join([win, mac, linux])


def build_notes(version: str, windows_signed: bool, mac_notarized: bool) -> str:
    v = version
    return f"""{changelog_section(v)}

## Downloads

| File | Platform | What it is |
| --- | --- | --- |
| `AutoTypeExpress-{v}-win64.zip` | Windows 10/11, 64-bit | **Recommended for Windows.** Unzip anywhere and run `AutoTypeExpress.exe`. |
| `AutoTypeExpress-{v}-win64-portable.exe` | Windows 10/11, 64-bit | Single-file build. Unpacks to a temporary folder on every start, so it starts slower and is more often flagged by antivirus heuristics. |
| `AutoTypeExpress-{v}-macos-arm64.dmg` | macOS 13+, Apple silicon | **Preview.** Open, drag the app to Applications. Needs the Accessibility permission. |
| `AutoTypeExpress-{v}-macos-x86_64.dmg` | macOS 13+, Intel | **Preview.** As above, for Intel Macs. |
| `AutoTypeExpress-{v}-linux-x86_64.AppImage` | Linux x86-64, X11 | **Preview.** Single file: `chmod +x` and run. |
| `AutoTypeExpress-{v}-linux-x86_64.tar.gz` | Linux x86-64, X11 | **Preview.** Portable folder; `install.sh` adds a menu entry. |
| `AutoTypeExpress-{v}-linux-arm64.AppImage` | Linux ARM64 (e.g. Raspberry Pi 5), X11, glibc 2.39+ | **Preview.** As the x86-64 AppImage. Needs Ubuntu 24.04+ or Raspberry Pi OS 13 (Trixie)+; not Raspberry Pi OS 12 (Bookworm). |
| `AutoTypeExpress-{v}-linux-arm64.tar.gz` | Linux ARM64, X11, glibc 2.39+ | **Preview.** Portable folder for ARM64. |
| `SHA256SUMS.txt` | all | SHA-256 checksums for the files above. |

**macOS and Linux builds are previews:** they pass automated real-keystroke tests on virtual
machines (GitHub Actions) but have not yet been tested on physical Macs, Linux PCs or a
Raspberry Pi. Known limitations: on macOS, switching between two windows of the same app while
typing can let one keystroke already in flight reach the other window (switching to another
app is protected: keystrokes go only to the app you started typing into), and typing can be
slower than configured at very short delays. Signing status is below. Details: https://github.com/{REPO}#testing-and-known-limitations

No installation and no administrator rights needed on any platform. On Linux, typing works in
X11 sessions only: Wayland does not let applications send keystrokes to other windows (see
{DOCS}/PLATFORMS.md).

## Verify your download

```powershell
Get-FileHash .\\AutoTypeExpress-{v}-win64.zip -Algorithm SHA256
```

```sh
sha256sum -c SHA256SUMS.txt --ignore-missing     # Linux
shasum -a 256 -c SHA256SUMS.txt --ignore-missing # macOS
gh attestation verify <file> --repo {REPO}
```

Compare the hash with `SHA256SUMS.txt`. The build-provenance attestation proves the file was
built by this repository's GitHub Actions workflow from the tagged source.

## Code signing

{signing_text(windows_signed, mac_notarized)}

Antivirus and signing guide: {DOCS}/ANTIVIRUS-AND-SIGNING.md
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("--signed", default="false", help="Windows binaries are signed")
    parser.add_argument("--macos-notarized", default="false")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    notes = build_notes(
        args.version,
        windows_signed=args.signed.lower() == "true",
        mac_notarized=args.macos_notarized.lower() == "true",
    )
    args.out.write_text(notes, encoding="utf-8", newline="\n")
    print(notes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
