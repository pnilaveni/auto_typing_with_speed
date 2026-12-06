# Contributing to AutoType Express

Thanks for helping! Bug reports, feature ideas, documentation fixes and code are all welcome.

## Reporting bugs and requesting features

Use the [issue templates](https://github.com/pnilaveni/auto_typing_with_speed/issues/new/choose).
For bugs, include your Windows version, the AutoType Express version, the application you were
typing into, the settings you used and the relevant lines from
`%APPDATA%\AutoType Express\logs\autotype-express.log`.

Report security vulnerabilities privately, as described in [SECURITY.md](SECURITY.md).

## Development

See [docs/BUILDING.md](docs/BUILDING.md) for setup, the project layout, checks and building.

1. Fork the repository and create a branch from `main` (for example `fix/focus-pause`).
2. Make your change, with tests where possible. The engine and text logic are covered by fast unit
   tests that use fake keyboard and focus objects; UI tests run headless with `pytest-qt`.
3. Run the checks before pushing:

   ```powershell
   ruff format src tests scripts
   ruff check src tests scripts
   mypy
   bandit -c pyproject.toml -r src -q
   python -m pytest -m "not integration"
   ```

4. Update `CHANGELOG.md` under **Unreleased** for user-visible changes.
5. Open a pull request describing what changed and how you tested it.

## Guidelines

- Keep the app lightweight: avoid new dependencies unless they are clearly needed. Every
  dependency must be added to `requirements/*.in` and the lock files regenerated with hashes.
- Never touch Qt widgets from a background thread; use signals (see `ui/bridge.py`).
- Do not add networking, telemetry, keyboard hooks or anything that reads what the user types.
- Do not commit built executables, and do not add packers (UPX), obfuscation or antivirus
  workarounds.
- Write user-facing text in plain, short sentences.

## License

By contributing you agree that your contributions are licensed under the
[GNU General Public License v3.0](LICENSE), the license of this project.
