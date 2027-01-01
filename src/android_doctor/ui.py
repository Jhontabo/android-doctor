"""Entrada y salida por terminal."""

from __future__ import annotations

import os
import re
import sys

from .advice import Advice, disclaimer
from .diagnosis import BAD, GOOD, WARN, Finding
from .facts import Facts
from .i18n import t
from .measure import VERDICT_NAMES
from .monitor import Gauge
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
    heading(t("Diagnosis"))
    print(f"{facts.brand} {facts.model}, Android {facts.android}".strip())
    print()
    for finding in findings:
        print(f"{color(_ICONS[finding.level], _COLORS[finding.level])} {finding.title}")
        if finding.detail:
            print(f"      {finding.detail}")
    if facts.top_memory:
        print("\n" + t("Using the most memory now:"))
        for name, size in facts.top_memory[:5]:
            print(f"      {size // 1024:>4} MB  {name}")


def show_advice(advice: list[Advice]) -> None:
    if not advice:
        return
    heading(t("Recommendations"))
    for item in advice:
        print(f"{color('->', '36')} {item.title}")
        print(f"      {item.detail}")
    print("\n" + disclaimer())


def parse_selection(text: str, total: int) -> set[int]:
    """Convierte '1 3-5' en {1, 3, 4, 5}. Lanza ValueError si algo no vale."""
    chosen: set[int] = set()
    for part in re.split(r"[\s,]+", text.strip()):
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not match:
            raise ValueError(t("I don't understand '{text}'.", text=part))
        first, last = int(match[1]), int(match[2] or match[1])
        if not 1 <= first <= last <= total:
            raise ValueError(t("'{text}' is not in the list.", text=part))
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
            print("        " + t("Effect: {effect}", effect=action.impact))
        none = t("none")
        print("\n" + t("Type numbers to select or clear them (example: 1 4-6), or '{none}' to clear all.", none=none))
        answer = input(t("Press Enter to continue: ")).strip().lower()
        if not answer:
            return
        if answer == none:
            for action in actions:
                action.selected = False
            continue
        try:
            for number in parse_selection(answer, len(actions)):
                actions[number - 1].selected = not actions[number - 1].selected
        except ValueError as exc:
            print(color(str(exc), "31"))


def confirm(question: str, word: str | None = None) -> bool:
    """Sin `word` basta un sí. Con `word` hay que escribirla tal cual."""
    expected = word or t("yes")
    answer = input(f"{question} " + t("Type {word} to continue: ", word=expected)).strip()
    if word:
        return answer == word
    return answer.lower().replace("í", "i") in (expected, "yes")


def show_result(action: Action, error: str) -> None:
    if error:
        print(f"{color('[X] ', '31')} {action.title}: {error}")
    else:
        print(f"{color('[ok]', '32')} {action.title}")


def compare_row(name: str, before: str, after: str, verdict: str) -> None:
    code = {"better": "32", "worse": "31"}.get(verdict, "0")
    print(f"{name:<34}{before:>10}{after:>10}   {color(t(VERDICT_NAMES[verdict]), code)}")



def bar(fraction: float, width: int = 20) -> str:
    filled = round(max(0.0, min(fraction, 1.0)) * width)
    return "[" + "#" * filled + "." * (width - filled) + "]"


def show_monitor(phone: str, rows: list[Gauge], waiting: str | None, interval: float, redraw: bool) -> None:
    """Una lectura del monitor. En una terminal se dibuja encima de la anterior."""
    if redraw:
        print("\033[H\033[J", end="")
    else:
        print()
    heading(t("Live monitor") + (f"  ·  {phone}" if phone else ""))
    print(t("Only reads. Updates every {seconds} s. Press Ctrl+C to stop.", seconds=f"{interval:g}"))
    print()
    if waiting:
        print(color(waiting, "33"))
        return
    width = max((len(row.label) for row in rows), default=0) + 2
    for row in rows:
        gauge = f"  {bar(row.fraction)}" if row.fraction is not None else ""
        detail = f"  {color(row.detail, '2')}" if row.detail else ""
        print(f"{row.label:<{width}}{color(row.value.ljust(7), '1;33' if row.alert else '1')}{gauge}{detail}")
