"""Write GitHub release notes for VERSION from CHANGELOG.md plus download/verification help.

Usage:  python scripts/release_notes.py 2.0.0 --signed false --out release-notes.md
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def changelog_section(version: str) -> str:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    match = re.search(
        rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", text, flags=re.M | re.S
    )
    if not match:
        raise SystemExit(f"CHANGELOG.md has no section for {version}")
    return match.group(1).strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("--signed", default="false")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    v = args.version
    signed = args.signed.lower() == "true"
    signing = (
        "The executables are Authenticode-signed and timestamped."
        if signed
        else "**These executables are not code-signed.** Windows SmartScreen may show "
        '"Windows protected your PC" and some antivirus products may warn about or quarantine '
        "unsigned new files. See the antivirus and signing guide below before running them."
    )
    notes = f"""{changelog_section(v)}

## Downloads

| File | What it is |
| --- | --- |
| `AutoTypeExpress-{v}-win64.zip` | **Recommended.** Unzip anywhere and run `AutoTypeExpress.exe`. |
| `AutoTypeExpress-{v}-win64-portable.exe` | Single-file build. Unpacks to a temporary folder on every start, so it starts slower and is more often flagged by antivirus heuristics. |
| `SHA256SUMS.txt` | SHA-256 checksums for the files above. |

Requires 64-bit Windows 10 or 11. No installation and no administrator rights needed.

## Verify your download

```powershell
Get-FileHash .\\AutoTypeExpress-{v}-win64.zip -Algorithm SHA256
gh attestation verify .\\AutoTypeExpress-{v}-win64.zip --repo pnilaveni/auto_typing_with_speed
```

Compare the hash with `SHA256SUMS.txt`. The build-provenance attestation proves the file was
built by this repository's GitHub Actions workflow from the tagged source.

## Code signing

{signing}

Antivirus and signing guide:
https://github.com/pnilaveni/auto_typing_with_speed/blob/main/docs/ANTIVIRUS-AND-SIGNING.md
"""
    args.out.write_text(notes, encoding="utf-8", newline="\n")
    print(notes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
