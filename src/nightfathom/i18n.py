"""Translations. The English text in the code is the key, locales/<language>.json holds the other languages.

To add a language, copy locales/de.json, translate the right-hand side and adjust "name" and "formats". Nothing else is needed.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

FOLDER = Path(__file__).with_name("locales")
ENGLISH = {
    "decimal": ".",
    "percent": "{value}%",
    "csv_delimiter": ",",
    "date": "{d.day} {month} {d.year}",
    "evening": "{weekday} {d.day} {month}",
    "weekdays": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    "months": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
}
_active = {"language": "en", "texts": {}, "formats": ENGLISH}


def languages() -> list[str]:
    return ["en", *sorted(file.stem for file in FOLDER.glob("*.json"))]


def language_name(code: str) -> str:
    """What the language calls itself."""
    return "English" if code == "en" else json.loads((FOLDER / f"{code}.json").read_text(encoding="utf-8")).get("name", code)


def system_language() -> str:
    """Two-letter code of the language Windows (or the shell) is set to."""
    if sys.platform == "win32":
        import ctypes
        import locale
        name = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
    else:
        name = next((os.environ[v] for v in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(v)), "")
    return name[:2].lower()


def use(name: str = "auto"):
    """Switch the language. What is not translated stays English."""
    name = system_language() if name == "auto" else name
    file = FOLDER / f"{name}.json"
    data = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    _active.update(language=name if data else "en", texts=data.get("texts", {}), formats={**ENGLISH, **data.get("formats", {})})


def language() -> str:
    return _active["language"]


def characters() -> set[str]:
    """What a font needs for texts in this language, and the letters of Western Europe in any case."""
    formats = _active["formats"]
    words = (*_active["texts"].values(), *formats["weekdays"], *formats["months"], "ÄÖÜäöüßàçéèêñåæøł–…×·")
    return {c for word in words for c in word if not c.isspace()}


def _(text: str, /, **values) -> str:
    translated = _active["texts"].get(text, text)
    return translated.format(**values) if values else translated


def number(value, digits=1) -> str:
    return "–" if value is None else f"{value:.{digits}f}".replace(".", _active["formats"]["decimal"])


def percent(value) -> str:
    return _active["formats"]["percent"].format(value=number(value, 0))


def csv_delimiter() -> str:
    return _active["formats"]["csv_delimiter"]


def _date(style, day) -> str:
    formats = _active["formats"]
    return formats[style].format(d=day, weekday=formats["weekdays"][day.weekday()], month=formats["months"][day.month - 1])


def date(day) -> str:
    return _date("date", day)


def evening(day) -> str:
    return _date("evening", day)
