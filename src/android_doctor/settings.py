"""Preferences and the folder where everything is stored."""

from __future__ import annotations

import json
import os
from pathlib import Path


def home() -> Path:
    return Path(os.environ.get("ANDROID_DOCTOR_HOME") or Path.home() / ".android-doctor")


def _file() -> Path:
    return home() / "ajustes.json"


def _read() -> dict:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def load(key: str) -> str | None:
    value = _read().get(key)
    return value if isinstance(value, str) else None


def save(key: str, value: str) -> None:
    try:
        home().mkdir(parents=True, exist_ok=True)
        _file().write_text(json.dumps({**_read(), key: value}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass  # remembering a preference is not essential
