"""Convierte los datos del teléfono en hallazgos comprensibles."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .facts import Facts

GB = 1024 * 1024  # los datos vienen en KB

GOOD, WARN, BAD = "bien", "atención", "problema"

# Se guarda algo de margen: 2 GB de RAM se anuncian como unos 1,8 útiles.
LOW_RAM = 3 * GB
HIGH_CYCLES = 800


@dataclass(frozen=True)
class Finding:
    level: str
    title: str
    detail: str


def gigabytes(kilobytes: int) -> str:
    return f"{kilobytes / GB:.1f} GB".replace(".", ",")


def _patch_age(facts: Facts) -> int | None:
    try:
        return (date.fromisoformat(facts.today) - date.fromisoformat(facts.patch)).days // 365
    except ValueError:
        return None


def diagnose(facts: Facts) -> list[Finding]:
    found: list[Finding] = []
    percent = facts.storage_percent
    if percent is not None and facts.storage_free is not None:
        free = gigabytes(facts.storage_free)
        if percent >= 85:
            found.append(
                Finding(BAD, f"Almacenamiento casi lleno ({percent} %)",
                        f"Quedan {free}. Un teléfono casi lleno se vuelve lento.")
            )
        elif percent >= 70:
            found.append(Finding(WARN, f"Almacenamiento al {percent} %", f"Quedan {free}."))
        else:
            found.append(Finding(GOOD, f"Almacenamiento al {percent} %", f"Quedan {free}."))

    if facts.ram_total:
        detail = f"{gigabytes(facts.ram_available)} disponibles ahora." if facts.ram_available else ""
        if facts.ram_total <= LOW_RAM:
            found.append(
                Finding(WARN, f"Poca memoria RAM ({gigabytes(facts.ram_total)})",
                        f"{detail} Conviene tener pocas apps trabajando a la vez.".strip())
            )
        else:
            found.append(Finding(GOOD, f"Memoria RAM: {gigabytes(facts.ram_total)}", detail))

    if facts.battery_temp is not None and facts.battery_temp >= 42:
        found.append(
            Finding(BAD, f"Batería caliente ({facts.battery_temp:.0f} °C)",
                    "Déjalo enfriar antes de optimizar: el calor frena el procesador.")
        )
    if facts.battery_cycles:
        if facts.battery_cycles >= HIGH_CYCLES:
            found.append(
                Finding(WARN, f"Batería muy usada ({facts.battery_cycles} ciclos)",
                        "Es probable que dure bastante menos que nueva.")
            )
        else:
            found.append(Finding(GOOD, f"Batería con {facts.battery_cycles} ciclos", ""))
    elif facts.battery_level is not None:
        found.append(
            Finding(GOOD, f"Batería al {facts.battery_level} %",
                    "Este teléfono no deja leer los ciclos, así que no puedo valorar su desgaste.")
        )

    age = _patch_age(facts)
    if age:
        found.append(
            Finding(WARN, f"Sin parches de seguridad desde hace {age} {'año' if age == 1 else 'años'}",
                    "Busca actualizaciones en Ajustes. Si no hay, evita manejar mucho dinero desde él.")
        )

    xiaomi = facts.brand.lower() in {"xiaomi", "redmi", "poco"}
    if xiaomi and facts.three_buttons and facts.launcher and facts.launcher != "com.miui.home":
        found.append(
            Finding(WARN, "Launcher alternativo con los 3 botones",
                    "Xiaomi reserva sus gestos para su propio launcher. Si quieres gestos, "
                    "HyperGesture los ofrece: https://github.com/h3nc4/HyperGesture")
        )
    return found
