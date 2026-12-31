"""Funciones puras que interpretan la salida de los comandos de Android.

El formato cambia entre versiones y fabricantes: si un dato no aparece, se
devuelve None o vacío. Nunca se inventa un valor.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Usage:
    launches: int
    last_used: str | None  # AAAA-MM-DD


def packages(text: str) -> set[str]:
    found = set()
    for line in text.splitlines():
        if line.startswith("package:"):
            found.add(line[len("package:") :].split()[0])
    return found


def meminfo(text: str) -> dict[str, int]:
    """Valores de /proc/meminfo en KB."""
    return {m[1]: int(m[2]) for m in re.finditer(r"^(\w+):\s+(\d+) kB", text, re.M)}


def df(text: str) -> tuple[int, int] | None:
    """Devuelve (usado, libre) en KB a partir de `df -k`."""
    for line in reversed(text.splitlines()):
        numbers = re.search(r"\s(\d+)\s+(\d+)\s+(\d+)\s+\d+%", line)
        if numbers:
            return int(numbers[2]), int(numbers[3])
    return None


def battery(text: str) -> dict[str, int]:
    values = {}
    for key in ("level", "temperature", "health"):
        match = re.search(rf"^\s*{key}: (-?\d+)", text, re.M)
        if match:
            values[key] = int(match[1])
    return values


def usage(text: str) -> dict[str, Usage]:
    """Aperturas y último uso por app. Vacío si el teléfono no da estos datos."""
    result: dict[str, Usage] = {}
    pattern = re.compile(r'package=(\S+) .*?lastTimeUsed="(\d{4}-\d\d-\d\d)[^"]*".*?appLaunchCount=(\d+)')
    for name, last, count in pattern.findall(text):
        launches = int(count)
        previous = result.get(name, Usage(0, None))
        # Sin aperturas, la fecha refleja actividad del sistema y no de la persona.
        date = last if launches else None
        result[name] = Usage(
            max(previous.launches, launches),
            max(filter(None, (previous.last_used, date)), default=None),
        )
    return result


def component_package(text: str) -> str | None:
    """Paquete de la última línea con forma paquete/actividad."""
    for line in reversed(text.splitlines()):
        match = re.fullmatch(r"\s*([\w.]+)/\S+\s*", line)
        if match:
            return match[1]
    return None


def role_holders(text: str) -> set[str]:
    return set(re.findall(r"holders=([\w.]+)", text))


def webview_package(text: str) -> str | None:
    match = re.search(r"Current WebView package[^:]*: \(([\w.]+),", text)
    return match[1] if match else None


def memory_by_process(text: str, limit: int = 8) -> list[tuple[str, int]]:
    """Procesos que más memoria usan, en KB, según `dumpsys meminfo`."""
    section = re.search(r"Total PSS by process:\n(.*?)(?:\n\s*\n|\Z)", text, re.S)
    if not section:
        return []
    rows = re.findall(r"^\s*([\d,.]+)K: (\S+)", section[1], re.M)
    return [(name, int(re.sub(r"\D", "", size))) for size, name in rows[:limit]]


def launch_time(text: str) -> int | None:
    """Milisegundos de un arranque en frío. Descarta los que no lo fueron."""
    state = re.search(r"LaunchState: (\w+)", text)
    if state and state[1] != "COLD":
        return None
    total = re.search(r"TotalTime: (\d+)", text)
    return int(total[1]) if total and int(total[1]) > 0 else None


def density(text: str) -> tuple[int, int | None] | None:
    """Devuelve (densidad física, densidad modificada)."""
    physical = re.search(r"Physical density: (\d+)", text)
    if not physical:
        return None
    override = re.search(r"Override density: (\d+)", text)
    return int(physical[1]), int(override[1]) if override else None


def appop_mode(text: str) -> str:
    """Modo de RUN_ANY_IN_BACKGROUND. 'default' si nadie lo ha cambiado."""
    match = re.search(r"RUN_ANY_IN_BACKGROUND: (\w+)", text)
    return match[1] if match else "default"
