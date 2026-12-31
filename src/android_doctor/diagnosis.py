"""Convierte los datos del teléfono en hallazgos comprensibles."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .facts import Facts
from .i18n import N_, decimal, t

GB = 1024 * 1024  # los datos vienen en KB

GOOD, WARN, BAD = "good", "warning", "problem"
LEVEL_NAMES = {GOOD: N_("Good"), WARN: N_("Warning"), BAD: N_("Problem")}

# Se guarda algo de margen: 2 GB de RAM se anuncian como unos 1,8 útiles.
LOW_RAM = 3 * GB
HIGH_CYCLES = 800


@dataclass(frozen=True)
class Finding:
    level: str
    title: str
    detail: str


def gigabytes(kilobytes: int) -> str:
    return f"{decimal(kilobytes / GB)} GB"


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
                Finding(BAD, t("Storage almost full ({percent}%)", percent=percent),
                        t("{free} left. A phone that is almost full slows down.", free=free))
            )
        elif percent >= 70:
            found.append(Finding(WARN, t("Storage {percent}% full", percent=percent), t("{free} left.", free=free)))
        else:
            found.append(Finding(GOOD, t("Storage {percent}% full", percent=percent), t("{free} left.", free=free)))

    if facts.ram_total:
        detail = t("{size} available now.", size=gigabytes(facts.ram_available)) if facts.ram_available else ""
        if facts.ram_total <= LOW_RAM:
            found.append(
                Finding(WARN, t("Low RAM ({size})", size=gigabytes(facts.ram_total)),
                        f"{detail} {t('Keep few apps running at once.')}".strip())
            )
        else:
            found.append(Finding(GOOD, t("RAM: {size}", size=gigabytes(facts.ram_total)), detail))

    if facts.battery_temp is not None and facts.battery_temp >= 42:
        found.append(
            Finding(BAD, t("Hot battery ({degrees} °C)", degrees=round(facts.battery_temp)),
                    t("Let it cool down before optimizing: heat slows the processor."))
        )
    if facts.battery_cycles:
        if facts.battery_cycles >= HIGH_CYCLES:
            found.append(
                Finding(WARN, t("Worn battery ({cycles} cycles)", cycles=facts.battery_cycles),
                        t("It probably lasts much less than when it was new."))
            )
        else:
            found.append(Finding(GOOD, t("Battery with {cycles} cycles", cycles=facts.battery_cycles), ""))
    elif facts.battery_level is not None:
        found.append(
            Finding(GOOD, t("Battery at {percent}%", percent=facts.battery_level),
                    t("This phone does not share its charge cycles, so I can't judge battery wear."))
        )

    age = _patch_age(facts)
    if age:
        found.append(
            Finding(WARN, t("No security patches for 1 year") if age == 1
                    else t("No security patches for {years} years", years=age),
                    t("Look for updates in Settings. If there are none, avoid managing much money from it."))
        )

    xiaomi = facts.brand.lower() in {"xiaomi", "redmi", "poco"}
    if xiaomi and facts.three_buttons and facts.launcher and facts.launcher != "com.miui.home":
        found.append(
            Finding(WARN, t("Third-party launcher with 3-button navigation"),
                    t("Xiaomi keeps its gestures for its own launcher. HyperGesture adds them to others: {url}",
                      url="https://github.com/h3nc4/HyperGesture"))
        )
    return found
