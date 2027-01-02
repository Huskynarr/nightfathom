"""Every text in the code has to be in every language file, with the same placeholders."""

import ast
import json
import string
from datetime import date
from pathlib import Path

import pytest

from nightfathom import i18n


def texts_in_code():
    found = set()
    for file in Path(i18n.__file__).parent.rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "_":
                found.add(node.args[0].value)
    return found


def placeholders(text):
    return sorted((name, spec) for _text, name, spec, _conversion in string.Formatter().parse(text) if name is not None)


@pytest.mark.parametrize("file", sorted(i18n.FOLDER.glob("*.json")), ids=lambda file: file.stem)
def test_translation_is_complete(file):
    texts = json.loads(file.read_text(encoding="utf-8"))["texts"]
    assert set(texts) == texts_in_code()
    for english, translated in texts.items():
        if "{" in english:
            assert placeholders(translated) == placeholders(english), english
        assert translated.strip(), english


def test_numbers_and_dates():
    day = date(2026, 12, 31)
    assert (i18n.number(12.34), i18n.number(None), i18n.date(day), i18n.evening(day)) == ("12.3", "–", "31 Dec 2026", "Thu 31 Dec")
    i18n.use("de")
    assert (i18n.number(12.34), i18n.csv_delimiter(), i18n.date(day), i18n.evening(day)) == ("12,3", ";", "31.12.2026", "Do 31.12.")


def test_unknown_language_falls_back_to_english():
    i18n.use("tlh")
    assert i18n.language() == "en" and i18n._("{h} h {m:02d} min", h=8, m=5) == "8 h 05 min"


def test_system_language(monkeypatch):
    monkeypatch.undo()
    monkeypatch.setattr(i18n.sys, "platform", "linux")
    monkeypatch.setenv("LC_ALL", "de_DE.UTF-8")
    i18n.use("auto")
    assert i18n.language() == "de"
