from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from autotype_express import settings
from autotype_express.settings import BUILTIN_PRESETS, Preset, Settings


def test_defaults_when_missing(tmp_path: Path) -> None:
    assert settings.load(tmp_path / "nope.json") == Settings()


def test_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    s = Settings(
        theme="dark",
        char_delay_ms=33,
        start_delay_s=2.5,
        repeat_count=4,
        jitter_pct=10,
        newline_between_repeats=True,
        skip_auto_indent=True,
        pause_on_focus_loss=False,
        minimize_on_start=True,
        stop_hotkey="F9",
        pause_hotkey="F8",
        remember_text=True,
        text="héllo 👋\nworld",
        presets={"Mine": Preset(12, 1.0, 2, 5)},
    )
    settings.save(s, path)
    assert settings.load(path) == s
    assert json.loads(path.read_text(encoding="utf-8"))["schema"] == settings.SCHEMA_VERSION


def test_text_not_persisted_unless_opted_in(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    settings.save(Settings(remember_text=False, text="secret"), path)
    assert "secret" not in path.read_text(encoding="utf-8")
    assert settings.load(path).text == ""


def test_corrupt_file_is_moved_aside(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    path.write_text("{not json", encoding="utf-8")
    assert settings.load(path) == Settings()
    assert (tmp_path / "s.json.bad").exists()


def test_non_object_root_is_corrupt(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    path.write_text("[1, 2]", encoding="utf-8")
    assert settings.load(path) == Settings()


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("theme", "neon"),
        ("char_delay_ms", -5),
        ("char_delay_ms", "fast"),
        ("char_delay_ms", 2.5),
        ("start_delay_s", 1e9),
        ("repeat_count", 0),
        ("jitter_pct", True),
        ("stop_hotkey", "Ctrl+Alt+Del"),
        ("pause_on_focus_loss", "yes"),
    ],
)
def test_invalid_values_fall_back_to_defaults(key: str, value: object) -> None:
    loaded = settings.from_dict({key: value})
    assert getattr(loaded, key) == getattr(Settings(), key)


def test_integral_float_is_accepted_for_int_fields() -> None:
    assert settings.from_dict({"char_delay_ms": 40.0}).char_delay_ms == 40


def test_invalid_presets_are_dropped() -> None:
    loaded = settings.from_dict(
        {
            "presets": {
                "ok": {"char_delay_ms": 10},
                "": {"char_delay_ms": 10},
                "x" * 100: {"char_delay_ms": 10},
                "bad": "nope",
            }
        }
    )
    assert list(loaded.presets) == ["ok"]
    assert loaded.presets["ok"].char_delay_ms == 10


def test_save_is_atomic_and_leaves_no_temp_files(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "s.json"
    settings.save(Settings(), path)
    settings.save(Settings(char_delay_ms=9), path)
    assert sorted(p.name for p in path.parent.iterdir()) == ["s.json"]


def test_config_dir_override(isolated_config: Path) -> None:
    assert settings.config_dir() == isolated_config
    assert settings.settings_path() == isolated_config / "settings.json"


def test_presets_apply_and_session_config() -> None:
    s = Settings()
    s.apply_preset(BUILTIN_PRESETS["Fast"])
    assert s.preset() == BUILTIN_PRESETS["Fast"]
    cfg = s.session_config("abc")
    assert cfg.char_delay_ms == BUILTIN_PRESETS["Fast"].char_delay_ms
    assert cfg.validate() == []


def test_builtin_presets_are_valid() -> None:
    for preset in BUILTIN_PRESETS.values():
        s = Settings()
        s.apply_preset(preset)
        assert s.session_config("x").validate() == []


@pytest.mark.parametrize(
    ("name", "ok"),
    [("Mine", True), ("", False), ("   ", False), ("Fast", False), ("x" * 41, False)],
)
def test_validate_preset_name(name: str, ok: bool) -> None:
    assert (settings.validate_preset_name(name) is None) is ok


@pytest.mark.skipif(sys.platform in ("win32", "darwin"), reason="X11 virtual-terminal keys")
def test_linux_never_offers_ctrl_alt_function_keys(tmp_path: Path) -> None:
    """Ctrl+Alt+F1..F12 switch the virtual terminal on Linux and never reach applications."""
    assert not [h for h in settings.PAUSE_HOTKEYS if h.startswith("Ctrl+Alt+F")]
    assert Settings().pause_hotkey == "Ctrl+Shift+F11"
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"pause_hotkey": "Ctrl+Alt+F11"}), encoding="utf-8")
    assert settings.load(path).pause_hotkey == "Ctrl+Shift+F11"
