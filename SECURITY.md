# Security policy

## Supported versions

Security fixes are made for the latest release only.

## Reporting a vulnerability

Please do **not** open a public issue for security problems. Use GitHub's private
[vulnerability reporting](https://github.com/pnilaveni/auto_typing_with_speed/security/advisories/new)
for this repository instead. Include the affected version, steps to reproduce and the impact.
You should receive a response within 7 days.

## What AutoType Express does and does not do

- It sends keystrokes only for the text in its editor, only after you press Start, and only to
  the foreground window.
- It does not install keyboard hooks and never reads or records what you type elsewhere. Global
  hotkeys use the Windows `RegisterHotKey` API.
- It makes no network connections and collects no telemetry.
- It runs with normal user rights and does not request administrator rights.
- Your text is saved to disk only if you turn on *Remember text between sessions*; it is then
  stored unencrypted in `%APPDATA%\AutoType Express\settings.json`. Do not use that option for
  passwords or other secrets.

## Verifying downloads

Official builds are produced only by this repository's GitHub Actions release workflow. Check the
SHA-256 checksum in `SHA256SUMS.txt` and the build-provenance attestation as described in the
[README](README.md#verify-your-download). Antivirus and signing details are in
[docs/ANTIVIRUS-AND-SIGNING.md](docs/ANTIVIRUS-AND-SIGNING.md).
