"""Recoge el estado del teléfono. Este módulo solo lee, nunca modifica."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from . import parsers
from .adb import Adb, AdbError
from .i18n import t


@dataclass
class Facts:
    brand: str = ""
    model: str = ""
    android: str = ""
    patch: str = ""
    today: str = ""
    ram_total: int | None = None  # KB
    ram_available: int | None = None
    storage_used: int | None = None
    storage_free: int | None = None
    battery_level: int | None = None
    battery_temp: float | None = None
    battery_cycles: int | None = None
    battery_health: int | None = None  # código BATTERY_HEALTH_* de Android
    three_buttons: bool | None = None
    enabled: set[str] = field(default_factory=set)
    third_party: set[str] = field(default_factory=set)
    usage: dict[str, parsers.Usage] = field(default_factory=dict)
    in_use: set[str] = field(default_factory=set)
    launcher: str | None = None
    top_memory: list[tuple[str, int]] = field(default_factory=list)

    @property
    def storage_percent(self) -> int | None:
        if self.storage_used is None or self.storage_free is None:
            return None
        total = self.storage_used + self.storage_free
        return round(100 * self.storage_used / total) if total else None


def _props(adb: Adb) -> dict[str, str]:
    names = {
        "brand": "ro.product.manufacturer",
        "model": "ro.product.model",
        "android": "ro.build.version.release",
        "patch": "ro.build.version.security_patch",
    }
    lines = adb.shell("; ".join(f"getprop {p}" for p in names.values())).split("\n")
    return {key: lines[i].strip() if i < len(lines) else "" for i, key in enumerate(names)}


def packages_in_use(adb: Adb) -> tuple[set[str], str | None]:
    """Apps de las que depende el sistema ahora mismo, y el launcher actual."""
    launcher = parsers.component_package(
        adb.shell(
            "cmd package resolve-activity --brief -a android.intent.action.MAIN "
            "-c android.intent.category.HOME"
        )
    )
    keyboard = parsers.component_package(adb.shell("settings get secure default_input_method"))
    webview = parsers.webview_package(adb.shell("dumpsys webviewupdate"))
    found = parsers.role_holders(adb.shell("dumpsys role"))
    found |= {p for p in (launcher, keyboard, webview) if p}
    for key in ("sms_default_application", "dialer_default_application"):
        value = adb.shell(f"settings get secure {key}").strip()
        if value and value != "null":
            found.add(value)
    services = adb.shell("settings get secure enabled_accessibility_services").strip()
    found |= {s.split("/")[0] for s in services.split(":") if "/" in s}
    return found, launcher


def _packages(adb: Adb, flag: str) -> set[str]:
    # Sin --user 0, Android falla si hay perfil de trabajo o apps duales.
    return parsers.packages(adb.shell(f"pm list packages --user 0 {flag}"))


def collect(
    adb: Adb,
    detailed: bool = True,
    progress: Callable[[float, str], None] = lambda fraction, text: None,
    processes: bool = True,
) -> Facts:
    """Lee el teléfono. `processes=False` omite `dumpsys meminfo`, que tarda varios segundos."""
    progress(0.05, t("Reading memory, storage, and battery"))
    memory = parsers.meminfo(adb.shell("cat /proc/meminfo"))
    storage = parsers.df(adb.shell("df -k /data"))
    battery = parsers.battery(adb.shell("dumpsys battery"))
    facts = Facts(
        **_props(adb),
        today=adb.shell("date +%Y-%m-%d").strip(),
        ram_total=memory.get("MemTotal"),
        ram_available=memory.get("MemAvailable"),
        storage_used=storage[0] if storage else None,
        storage_free=storage[1] if storage else None,
        battery_level=battery.get("level"),
        battery_temp=battery["temperature"] / 10 if "temperature" in battery else None,
        battery_health=battery.get("health"),
        enabled=_packages(adb, "-e"),
        third_party=_packages(adb, "-3"),
    )
    if not facts.enabled:
        raise AdbError(t("The phone did not return its list of apps, so I can't suggest safe changes."))
    if detailed:
        progress(0.3, t("Checking which apps are in use"))
        cycles = adb.shell("cat /sys/class/power_supply/battery/cycle_count 2>/dev/null").strip()
        facts.battery_cycles = int(cycles) if cycles.isdigit() and int(cycles) > 0 else None
        mode = adb.shell("settings get secure navigation_mode").strip()
        facts.three_buttons = mode == "0" if mode.isdigit() else None
        facts.in_use, facts.launcher = packages_in_use(adb)
        progress(0.5, t("Checking when you last used each app"))
        facts.usage = parsers.usage(adb.shell("dumpsys usagestats", timeout=60))
    if detailed and processes:
        progress(0.7, t("Measuring what is using memory"))
        facts.top_memory = parsers.memory_by_process(adb.shell("dumpsys meminfo", timeout=60))
    return facts
