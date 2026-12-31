"""Entrada y salida por terminal."""

from __future__ import annotations

import os
import re
import sys

from .diagnosis import BAD, GOOD, WARN, Finding
from .facts import Facts
from .plan import Action

_COLORS = {GOOD: "32", WARN: "33", BAD: "31"}
_ICONS = {GOOD: "[ok]", WARN: "[!] ", BAD: "[X] "}


def setup() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    if os.name == "nt":
        os.system("")  # activa los colores en la consola de Windows


def color(text: str, code: str) -> str:
    if os.environ.get("NO_COLOR") or not sys.stdout.isatty():
        return text
    return f"\033[{code}m{text}\033[0m"


def heading(text: str) -> None:
    print("\n" + color(text, "1"))
    print("-" * len(text))


def show_diagnosis(facts: Facts, findings: list[Finding]) -> None:
    heading("Diagnóstico")
    print(f"{facts.brand} {facts.model}, Android {facts.android}".strip())
    print()
    for finding in findings:
        print(f"{color(_ICONS[finding.level], _COLORS[finding.level])} {finding.title}")
        if finding.detail:
            print(f"      {finding.detail}")
    if facts.top_memory:
        print("\nLo que más memoria usa ahora:")
        for name, size in facts.top_memory[:5]:
            print(f"      {size // 1024:>4} MB  {name}")


def parse_selection(text: str, total: int) -> set[int]:
    """Convierte '1 3-5' en {1, 3, 4, 5}. Lanza ValueError si algo no vale."""
    chosen: set[int] = set()
    for part in re.split(r"[\s,]+", text.strip()):
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not match:
            raise ValueError(f"No entiendo '{part}'.")
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= total:
            raise ValueError(f"'{part}' está fuera de la lista.")
        chosen.update(range(first, last + 1))
    return chosen


def choose(title: str, actions: list[Action]) -> None:
    """Deja marcar y desmarcar cambios. Modifica `selected` en cada acción."""
    if not actions:
        return
    while True:
        heading(title)
        for number, action in enumerate(actions, 1):
            mark = color("[x]", "32") if action.selected else "[ ]"
            note = f"  ({action.note})" if action.note else ""
            print(f"{number:>3} {mark} {action.title}{note}")
            print(f"        Efecto: {action.impact}")
        print("\nEscribe números para marcar o desmarcar (ejemplo: 1 4-6), 'nada' para desmarcar")
        answer = input("todo, o Enter para seguir: ").strip().lower()
        if not answer:
            return
        if answer == "nada":
            for action in actions:
                action.selected = False
            continue
        try:
            for number in parse_selection(answer, len(actions)):
                actions[number - 1].selected = not actions[number - 1].selected
        except ValueError as exc:
            print(color(str(exc), "31"))


def confirm(question: str, word: str = "si") -> bool:
    answer = input(f"{question} Escribe {word} para continuar: ").strip()
    if word == "si":
        return answer.lower() in ("si", "sí")
    return answer == word


def show_result(action: Action, error: str) -> None:
    if error:
        print(f"{color('[X] ', '31')} {action.title}: {error}")
    else:
        print(f"{color('[ok]', '32')} {action.title}")


def compare_row(name: str, before: str, after: str, verdict: str) -> None:
    code = {"mejor": "32", "peor": "31"}.get(verdict, "0")
    print(f"{name:<34}{before:>10}{after:>10}   {color(verdict, code)}")

