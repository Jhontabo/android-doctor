"""Mide el teléfono para saber si un cambio sirvió de verdad."""

from __future__ import annotations

import shlex
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from statistics import median

from . import catalog, parsers
from .adb import Adb
from .diagnosis import gigabytes
from .i18n import N_, t

# Diferencias menores entran en la variación normal entre dos mediciones.
NOISE = 0.15
ROUNDS = 4

CANDIDATES = (
    "com.whatsapp",
    "com.facebook.lite",
    "com.google.android.dialer",
    "com.samsung.android.dialer",
    "com.android.settings",
)


@dataclass
class Measurement:
    ram_available: int | None = None  # KB
    storage_free: int | None = None  # KB
    launches: dict[str, int] = field(default_factory=dict)  # ms


def launch_median(adb: Adb, package: str, sleep: Callable[[float], None] = time.sleep) -> int | None:
    """Mediana de arranques en frío, descartando el primero, que siempre es más lento."""
    name = shlex.quote(package)
    output = adb.shell(
        "cmd package resolve-activity --brief -a android.intent.action.MAIN "
        f"-c android.intent.category.LAUNCHER {name}"
    )
    if parsers.component_package(output) != package:
        return None
    component = shlex.quote(output.strip().splitlines()[-1].strip())
    times = []
    for attempt in range(ROUNDS):
        adb.shell(f"am force-stop --user 0 {name}")
        sleep(0.5)
        elapsed = parsers.launch_time(adb.shell(f"am start -W -n {component}"))
        if attempt and elapsed:
            times.append(elapsed)
        adb.shell("input keyevent KEYCODE_HOME")
        sleep(0.4)
    return round(median(times)) if len(times) >= 2 else None


def measure(
    adb: Adb,
    enabled: set[str],
    launches: bool = True,
    sleep: Callable[[float], None] = time.sleep,
    progress: Callable[[float], None] = lambda fraction: None,
) -> Measurement:
    result = Measurement()
    if launches:
        # Con la pantalla bloqueada los tiempos no significan nada.
        adb.shell("input keyevent KEYCODE_WAKEUP; wm dismiss-keyguard; sleep 1; input keyevent KEYCODE_HOME")
        sleep(2)
        for done, package in enumerate(CANDIDATES):
            progress(done / len(CANDIDATES))
            if package in enabled and not catalog.handles_money(package):
                elapsed = launch_median(adb, package, sleep)
                if elapsed:
                    result.launches[package] = elapsed
    progress(0.9)
    sleep(5)
    result.ram_available = parsers.meminfo(adb.shell("cat /proc/meminfo")).get("MemAvailable")
    storage = parsers.df(adb.shell("df -k /data"))
    result.storage_free = storage[1] if storage else None
    return result


@dataclass(frozen=True)
class Row:
    name: str
    before: str
    after: str
    verdict: str


def compare(before: Measurement, after: Measurement) -> list[Row]:
    rows = []
    for name, old, new in (
        (t("Available memory"), before.ram_available, after.ram_available),
        (t("Free storage"), before.storage_free, after.storage_free),
    ):
        if old and new:
            rows.append(Row(name, gigabytes(old), gigabytes(new), verdict(old, new, lower_is_better=False)))
    for package, old in before.launches.items():
        new = after.launches.get(package)
        if new:
            result = verdict(old, new, lower_is_better=True)
            rows.append(Row(t("Open {app}", app=package), f"{old} ms", f"{new} ms", result))
    return rows


VERDICT_NAMES = {"better": N_("better"), "worse": N_("worse"), "same": N_("same")}


def verdict(before: float, after: float, lower_is_better: bool) -> str:
    """'better', 'worse' o 'same', tratando como igual lo que puede ser ruido."""
    if not before:
        return "same"
    change = (after - before) / before
    if abs(change) < NOISE:
        return "same"
    return "better" if (change < 0) == lower_is_better else "worse"
