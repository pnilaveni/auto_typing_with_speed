"""Settings and presets, persisted as JSON in the user's roaming AppData folder.

Loading never fails: unknown keys are ignored, invalid values fall back to defaults and a
corrupt file is moved aside (``settings.json.bad``) so the app always starts.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import sys
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from autotype_express import engine
from autotype_express._meta import APP_NAME

log = logging.getLogger(__name__)

SCHEMA_VERSION = 1
THEMES = ("system", "light", "dark")
STOP_HOTKEYS = ("Ctrl+Alt+Esc", "Ctrl+Shift+F12", "Pause", "F9")
# On Linux/BSD X servers Ctrl+Alt+F1..F12 switch to a virtual terminal and never reach
# applications, so Ctrl+Alt+F11 is not offered there.
_CTRL_ALT_FN_RESERVED = sys.platform not in ("win32", "darwin")
PAUSE_HOTKEYS = (
    ("Ctrl+Shift+F11", "F8")
    if _CTRL_ALT_FN_RESERVED
    else ("Ctrl+Alt+F11", "Ctrl+Shift+F11", "F8")
)
MAX_PRESETS = 50
MAX_PRESET_NAME = 40


@dataclass(frozen=True, slots=True)
class Preset:
    """Speed-related settings that can be saved under a name."""

    char_delay_ms: int = 50
    start_delay_s: float = 5.0
    repeat_count: int = 1
    jitter_pct: int = 0


BUILTIN_PRESETS: dict[str, Preset] = {
    "Careful": Preset(char_delay_ms=150, start_delay_s=5.0, jitter_pct=0),
    "Natural": Preset(char_delay_ms=90, start_delay_s=5.0, jitter_pct=35),
    "Fast": Preset(char_delay_ms=20, start_delay_s=3.0, jitter_pct=0),
    "Maximum": Preset(char_delay_ms=2, start_delay_s=3.0, jitter_pct=0),
}


@dataclass(slots=True)
class Settings:
    schema: int = SCHEMA_VERSION
    theme: str = "system"
    char_delay_ms: int = 50
    start_delay_s: float = 5.0
    repeat_count: int = 1
    jitter_pct: int = 0
    newline_between_repeats: bool = False
    skip_auto_indent: bool = False
    pause_on_focus_loss: bool = True
    resume_delay_s: float = 3.0
    minimize_on_start: bool = False
    stop_hotkey: str = STOP_HOTKEYS[0]
    pause_hotkey: str = PAUSE_HOTKEYS[0]
    remember_text: bool = False
    text: str = ""
    window_geometry: str = ""
    presets: dict[str, Preset] = field(default_factory=dict)

    def preset(self) -> Preset:
        return Preset(self.char_delay_ms, self.start_delay_s, self.repeat_count, self.jitter_pct)

    def apply_preset(self, preset: Preset) -> None:
        self.char_delay_ms = preset.char_delay_ms
        self.start_delay_s = preset.start_delay_s
        self.repeat_count = preset.repeat_count
        self.jitter_pct = preset.jitter_pct

    def session_config(self, text: str) -> engine.SessionConfig:
        return engine.SessionConfig(
            text=text,
            char_delay_ms=self.char_delay_ms,
            start_delay_s=self.start_delay_s,
            repeat_count=self.repeat_count,
            jitter_pct=self.jitter_pct,
            newline_between_repeats=self.newline_between_repeats,
            skip_auto_indent=self.skip_auto_indent,
            pause_on_focus_loss=self.pause_on_focus_loss,
            resume_delay_s=self.resume_delay_s,
        )


def config_dir() -> Path:
    override = os.environ.get("AUTOTYPE_EXPRESS_CONFIG_DIR")
    if override:
        return Path(override)
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autotype-express"


def settings_path() -> Path:
    return config_dir() / "settings.json"


# ----------------------------------------------------------------------------- validation
def _num(value: Any, default: float, bounds: tuple[float, float], *, integer: bool) -> Any:
    if isinstance(value, bool) or not isinstance(value, int | float) or value != value:
        return default
    if integer and isinstance(value, float):
        if not value.is_integer():
            return default
        value = int(value)
    lo, hi = bounds
    return value if lo <= value <= hi else default


def _choice(value: Any, options: tuple[str, ...], default: str) -> str:
    return value if value in options else default


def _preset_from(data: Any) -> Preset | None:
    if not isinstance(data, dict):
        return None
    d = Preset()
    return Preset(
        char_delay_ms=_num(
            data.get("char_delay_ms"), d.char_delay_ms, engine.CHAR_DELAY_MS, integer=True
        ),
        start_delay_s=float(
            _num(data.get("start_delay_s"), d.start_delay_s, engine.START_DELAY_S, integer=False)
        ),
        repeat_count=_num(
            data.get("repeat_count"), d.repeat_count, engine.REPEAT_COUNT, integer=True
        ),
        jitter_pct=_num(data.get("jitter_pct"), d.jitter_pct, engine.JITTER_PCT, integer=True),
    )


def from_dict(data: dict[str, Any]) -> Settings:
    d = Settings()
    s = Settings(
        theme=_choice(data.get("theme"), THEMES, d.theme),
        char_delay_ms=_num(
            data.get("char_delay_ms"), d.char_delay_ms, engine.CHAR_DELAY_MS, integer=True
        ),
        start_delay_s=float(
            _num(data.get("start_delay_s"), d.start_delay_s, engine.START_DELAY_S, integer=False)
        ),
        repeat_count=_num(
            data.get("repeat_count"), d.repeat_count, engine.REPEAT_COUNT, integer=True
        ),
        jitter_pct=_num(data.get("jitter_pct"), d.jitter_pct, engine.JITTER_PCT, integer=True),
        resume_delay_s=float(
            _num(data.get("resume_delay_s"), d.resume_delay_s, engine.RESUME_DELAY_S, integer=False)
        ),
        stop_hotkey=_choice(data.get("stop_hotkey"), STOP_HOTKEYS, d.stop_hotkey),
        pause_hotkey=_choice(data.get("pause_hotkey"), PAUSE_HOTKEYS, d.pause_hotkey),
    )
    for name in (
        "newline_between_repeats",
        "skip_auto_indent",
        "pause_on_focus_loss",
        "minimize_on_start",
        "remember_text",
    ):
        value = data.get(name)
        if isinstance(value, bool):
            setattr(s, name, value)
    geometry = data.get("window_geometry")
    if isinstance(geometry, str) and len(geometry) < 4096:
        s.window_geometry = geometry
    text = data.get("text")
    if s.remember_text and isinstance(text, str) and len(text) <= engine.MAX_TEXT_CHARS:
        s.text = text
    presets = data.get("presets")
    if isinstance(presets, dict):
        for name, value in list(presets.items())[:MAX_PRESETS]:
            preset = _preset_from(value)
            if isinstance(name, str) and preset and 0 < len(name.strip()) <= MAX_PRESET_NAME:
                s.presets[name.strip()] = preset
    return s


def to_dict(settings: Settings) -> dict[str, Any]:
    data = asdict(settings)
    data["schema"] = SCHEMA_VERSION
    if not settings.remember_text:
        data["text"] = ""
    data["presets"] = {name: asdict(p) for name, p in settings.presets.items()}
    return data


# ---------------------------------------------------------------------------- persistence
def load(path: Path | None = None) -> Settings:
    path = path or settings_path()
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return Settings()
    except OSError:
        log.warning("Could not read settings from %s", path, exc_info=True)
        return Settings()
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("settings root is not an object")
        return from_dict(data)
    except ValueError:
        log.warning("Settings file %s is corrupt; using defaults", path, exc_info=True)
        with contextlib.suppress(OSError):
            path.replace(path.with_name(path.name + ".bad"))
        return Settings()


def save(settings: Settings, path: Path | None = None) -> None:
    """Write settings atomically (temp file + rename) so a crash never corrupts them."""
    path = path or settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(to_dict(settings), indent=2, ensure_ascii=False)
    fd, tmp = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def validate_preset_name(name: str) -> str | None:
    """Return an error message, or None if ``name`` is usable."""
    name = name.strip()
    if not name:
        return "Preset name cannot be empty."
    if len(name) > MAX_PRESET_NAME:
        return f"Preset name must be at most {MAX_PRESET_NAME} characters."
    if name in BUILTIN_PRESETS:
        return f"'{name}' is a built-in preset name."
    return None
