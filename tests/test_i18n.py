"""Checks every translation file. These run on each pull request."""

import ast
import json
import re
from pathlib import Path

import pytest

from android_doctor import catalog, cli, i18n, settings
from android_doctor.facts import collect

PACKAGE = Path(i18n.__file__).parent
FILES = sorted((PACKAGE / "locales").glob("*.json"))


def source_texts():
    found = set()
    for path in PACKAGE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("t", "N_"):
                if isinstance(node.args[0], ast.Constant):
                    found.add(node.args[0].value)
    for entry in catalog.load():
        found |= {entry.name, entry.impact}
    return found


def fields(text):
    return sorted(re.findall(r"\{(\w*)\}", text))


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_translation_file_is_valid(path):
    texts = json.loads(path.read_text(encoding="utf-8"))
    about = texts.pop("_language")
    assert about["name"].strip() and about["decimal"] in (".", ",")
    unknown = set(texts) - source_texts()
    assert not unknown, f"These texts are no longer in the program: {sorted(unknown)}"
    for english, translated in texts.items():
        assert translated.strip(), f"Empty translation: {english!r}"
        assert fields(english) == fields(translated), f"The {{...}} parts must match: {english!r}"


def test_spanish_is_complete():
    texts = json.loads((PACKAGE / "locales" / "es.json").read_text(encoding="utf-8"))
    assert not source_texts() - set(texts)


def test_missing_texts_fall_back_to_english():
    assert i18n.t("This text has no translation {n}", n=1) == "This text has no translation 1"


def test_language_priority(monkeypatch):
    monkeypatch.delenv("ANDROID_DOCTOR_LANG")
    monkeypatch.setattr(i18n, "_system_language", lambda: "es")
    i18n.start()
    assert i18n.language() == "es"
    settings.save("language", "en")
    i18n.start()
    assert i18n.language() == "en"
    i18n.start("es")
    assert i18n.language() == "es"
    monkeypatch.setattr(i18n, "_system_language", lambda: "xx")
    settings.save("language", "xx")
    i18n.start()
    assert i18n.language() == "en"


def test_command_line_in_english(phone, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_connect", lambda args: phone)
    before = phone.snapshot()
    answers = iter(["", "", "", "yes", "yes"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    assert cli.main(["--lang", "en", "optimize", "--profile", "senior"]) == 0
    assert cli.main(["--lang", "en", "undo"]) == 0
    out = capsys.readouterr().out
    assert "Storage almost full (89%)" in out and "2.4 GB left" in out
    assert "Disable Motorola help" in out
    assert not re.search("[áéíóúñ¿¡]", out)
    assert phone.snapshot() == before


def test_spanish_names_still_work():
    args = cli.build_parser().parse_args(["optimizar", "--perfil", "mayor", "--medir"])
    assert args.profile == "senior" and args.measure and args.run is cli.cmd_optimize


def test_facts_do_not_depend_on_language(phone):
    spanish = collect(phone)
    i18n.set_language("en")
    assert collect(phone) == spanish
