"""Recomendaciones generales según lo que informa el teléfono.

Son orientativas: solo se dan cuando el dato existe y es claro, con umbrales
prudentes. Si un teléfono no entrega un dato, esa recomendación se omite.
Nunca reemplazan la revisión de una persona experta.
"""

from __future__ import annotations

from dataclasses import dataclass

from .diagnosis import HIGH_CYCLES, LOW_RAM, patch_age
from .facts import Facts
from .i18n import t

# Códigos de BatteryManager.BATTERY_HEALTH_* que da `dumpsys battery`.
HEALTH_OVERHEAT, HEALTH_DEAD, HEALTH_OVER_VOLTAGE, HEALTH_FAILURE = 3, 4, 5, 6

HOT = 42  # °C, el mismo límite del diagnóstico
FULL_STORAGE = 85  # %
OLD_PATCH_YEARS = 2
OLD_ANDROID = 10  # Muchas apps, Chrome incluido, ya no se actualizan por debajo de esta versión.


@dataclass(frozen=True)
class Advice:
    title: str
    detail: str


def disclaimer() -> str:
    return t(
        "These are general recommendations based on what the phone reports. They don't replace a check by a "
        "technician: if you have doubts, the best option is to take the phone to an expert."
    )


def _android_major(version: str) -> int | None:
    head = version.split(".")[0].strip()
    return int(head) if head.isdigit() else None


def recommend(facts: Facts) -> list[Advice]:
    found: list[Advice] = []

    health = facts.battery_health
    if health in (HEALTH_DEAD, HEALTH_FAILURE, HEALTH_OVER_VOLTAGE):
        found.append(
            Advice(t("Replacing the battery is recommended"),
                   t("The phone reports a battery fault. Have a technician check it, and don't leave it charging "
                     "unattended in the meantime."))
        )
    elif facts.battery_cycles and facts.battery_cycles >= HIGH_CYCLES:
        found.append(
            Advice(t("Consider replacing the battery"),
                   t("It has {cycles} charge cycles. After about {limit}, a battery usually holds noticeably less "
                     "charge. A technician can tell you whether it is worth replacing.",
                     cycles=facts.battery_cycles, limit=HIGH_CYCLES))
        )

    hot = facts.battery_temp is not None and facts.battery_temp >= HOT
    if hot or health == HEALTH_OVERHEAT:
        found.append(
            Advice(t("Let the phone cool down"),
                   t("Unplug it, close the camera and games, and take it out of the sun or its case. If it often "
                     "gets hot without heavy use, have it checked."))
        )

    percent = facts.storage_percent
    if percent is not None and percent >= FULL_STORAGE:
        found.append(
            Advice(t("Free up storage"),
                   t("Delete videos and photos you already have a copy of, empty Downloads, and clear WhatsApp "
                     "media you no longer need. Keeping at least 15% free helps it run smoothly."))
        )

    if facts.ram_total and facts.ram_total <= LOW_RAM:
        found.append(
            Advice(t("Use lighter apps"),
                   t("With little RAM, Lite versions of apps and keeping few apps open help. If it still falls "
                     "short for what you need, a phone with more memory may serve you better."))
        )

    years = patch_age(facts)
    if years is not None and years >= OLD_PATCH_YEARS:
        found.append(
            Advice(t("Be careful with banking and personal data"),
                   t("This phone has not received security updates for a long time. For banking apps and "
                     "sensitive data, a phone that still gets updates is safer."))
        )

    major = _android_major(facts.android)
    if major is not None and major < OLD_ANDROID:
        found.append(
            Advice(t("Old Android version"),
                   t("On Android {version}, more and more apps stop updating or working. Check for a system "
                     "update in Settings.", version=facts.android))
        )
    return found
