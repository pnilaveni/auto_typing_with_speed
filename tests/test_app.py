from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from autotype_express import __version__, app


def test_version_flag(capsys) -> None:  # type: ignore[no-untyped-def]
    assert app.main(["--version"]) == 0
    assert __version__ in capsys.readouterr().out


def test_self_test_passes(qapp, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    report = tmp_path / "report.json"
    assert app.main(["--self-test", "--self-test-report", str(report)]) == 0
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["passed"] is True
    assert data["unicode"] is True


def test_module_entry_point_runs_in_subprocess(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "autotype_express", "--version"],
        env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0
    assert __version__ in result.stdout


def test_metadata_is_consistent() -> None:
    from autotype_express import _meta

    assert _meta.APP_NAME == "AutoType Express"
    parts = _meta.__version__.split(".")
    assert len(parts) == 3 and all(p.isdigit() for p in parts)
