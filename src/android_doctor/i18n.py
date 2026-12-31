"""Languages.

The source text is English and lives in the code, inside t("..."). Every other
language is one file, locales/<code>.json, that maps each English text to its
translation. Anything missing is shown in English. See docs/translating.md.
"""

from __future__ import annotations

import json
import locale
import os
import sys
from importlib import resources
from typing import Any

from . import settings

ENGLISH = {"name": "English", "decimal": "."}

_started = False
_code = "en"
_about = ENGLISH
_texts: dict[str, str] = {}


def N_(text: str) -> str:
    """Marks a text that is translated later, when it is shown."""
    return text


def t(text: str, /, **values: Any) -> str:
    translated = _texts.get(text, text)
    return translated.format(**values) if values else translated


def _read(code: str) -> dict[str, Any]:
    return json.loads(resources.files(__package__).joinpath(f"locales/{code}.json").read_text(encoding="utf-8"))


def available() -> dict[str, str]:
    """Language codes and the name each language gives itself."""
    codes = sorted(
        item.name.removesuffix(".json")
        for item in resources.files(__package__).joinpath("locales").iterdir()
        if item.name.endswith(".json")
    )
    return {"en": ENGLISH["name"], **{code: _read(code)["_language"]["name"] for code in codes}}


def language() -> str:
    return _code


def set_language(code: str) -> None:
    global _code, _about, _texts
    if code == "en":
        _code, _about, _texts = "en", ENGLISH, {}
        return
    texts = _read(code)
    _about = texts.pop("_language")
    _code, _texts = code, texts


def _system_language() -> str:
    if sys.platform == "win32":
        import ctypes

        name = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
    else:
        names = (os.environ.get(key) for key in ("LC_ALL", "LC_MESSAGES", "LANG"))
        name = next(filter(None, names), "") or locale.getlocale()[0] or ""
    return name[:2].lower()


def started() -> bool:
    """True once a language was chosen, so the window respects --lang."""
    return _started


def start(requested: str | None = None) -> None:
    """Uses the first known language: requested, environment, saved, system, English."""
    global _started
    _started = True
    known = available()
    options = (requested, os.environ.get("ANDROID_DOCTOR_LANG"), settings.load("language"), _system_language())
    set_language(next((code for code in options if code in known), "en"))


def decimal(number: float) -> str:
    return f"{number:.1f}".replace(".", _about["decimal"])
