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


PROPS = {
    "brand": "ro.product.manufacturer",
    "model": "ro.product.model",
    "android": "ro.build.version.release",
    "patch": "ro.build.version.security_patch",
}


def batch(adb: Adb, parts: dict[str, str]) -> dict[str, str]:
    """Varias lecturas en una sola llamada a adb: cada llamada cuesta un proceso y un viaje por USB.

    Cada parte empieza con `echo ::nombre`. Si un comando falla, su parte queda vacía y las demás siguen.
    """
    command = "; ".join(f"echo ::{name}; {read} 2>/dev/null" for name, read in parts.items())
    return parsers.sections(adb.shell(command))


def _props(found: dict[str, str]) -> dict[str, str]:
    return {key: found.get(f"prop_{key}", "").strip() for key in PROPS}


def _setting(value: str) -> str:
    value = value.strip()
    return "" if value == "null" else value


def packages_in_use(found: dict[str, str]) -> tuple[set[str], str | None]:
    """Apps de las que depende el sistema ahora mismo, y el launcher actual."""
    launcher = parsers.component_package(found.get("home", ""))
    keyboard = parsers.component_package(found.get("keyboard", ""))
    webview = parsers.webview_package(found.get("webview", ""))
    result = parsers.role_holders(found.get("role", ""))
    result |= {p for p in (launcher, keyboard, webview) if p}
    result |= {value for key in ("sms", "dialer") if (value := _setting(found.get(key, "")))}
    services = _setting(found.get("accessibility", ""))
    result |= {s.split("/")[0] for s in services.split(":") if "/" in s}
    return result, launcher


def usage(adb: Adb) -> dict[str, parsers.Usage]:
    """Uso de cada app. Se filtra en el teléfono: la salida completa puede pesar varios MB por USB."""
    text = adb.shell("dumpsys usagestats | grep appLaunchCount", timeout=60)
    if not text.strip():  # sin grep o con otro formato: se lee todo, como antes
        text = adb.shell("dumpsys usagestats", timeout=60)
    return parsers.usage(text)


def collect(
    adb: Adb,
    detailed: bool = True,
    progress: Callable[[float, str], None] = lambda fraction, text: None,
    processes: bool = True,
) -> Facts:
    """Lee el teléfono. `processes=False` omite `dumpsys meminfo`, que tarda varios segundos."""
    progress(0.05, t("Reading memory, storage, and battery"))
    # Sin --user 0, Android falla si hay perfil de trabajo o apps duales.
    found = batch(adb, {
        **{f"prop_{key}": f"getprop {prop}" for key, prop in PROPS.items()},
        "today": "date +%Y-%m-%d",
        "memory": "cat /proc/meminfo",
        "storage": "df -k /data",
        "battery": "dumpsys battery",
        "enabled": "pm list packages --user 0 -e",
        "third_party": "pm list packages --user 0 -3",
    })
    memory = parsers.meminfo(found.get("memory", ""))
    storage = parsers.df(found.get("storage", ""))
    battery = parsers.battery(found.get("battery", ""))
    facts = Facts(
        **_props(found),
        today=found.get("today", "").strip(),
        ram_total=memory.get("MemTotal"),
        ram_available=memory.get("MemAvailable"),
        storage_used=storage[0] if storage else None,
        storage_free=storage[1] if storage else None,
        battery_level=battery.get("level"),
        battery_temp=battery["temperature"] / 10 if "temperature" in battery else None,
        battery_health=battery.get("health"),
        enabled=parsers.packages(found.get("enabled", "")),
        third_party=parsers.packages(found.get("third_party", "")),
    )
    if not facts.enabled:
        raise AdbError(t("The phone did not return its list of apps, so I can't suggest safe changes."))
    if detailed:
        progress(0.3, t("Checking which apps are in use"))
        found = batch(adb, {
            "cycles": "cat /sys/class/power_supply/battery/cycle_count",
            "navigation": "settings get secure navigation_mode",
            "home": "cmd package resolve-activity --brief -a android.intent.action.MAIN "
            "-c android.intent.category.HOME",
            "keyboard": "settings get secure default_input_method",
            "webview": "dumpsys webviewupdate",
            "role": "dumpsys role",
            "sms": "settings get secure sms_default_application",
            "dialer": "settings get secure dialer_default_application",
            "accessibility": "settings get secure enabled_accessibility_services",
        })
        cycles = found.get("cycles", "").strip()
        facts.battery_cycles = int(cycles) if cycles.isdigit() and int(cycles) > 0 else None
        mode = found.get("navigation", "").strip()
        facts.three_buttons = mode == "0" if mode.isdigit() else None
        facts.in_use, facts.launcher = packages_in_use(found)
        progress(0.5, t("Checking when you last used each app"))
        facts.usage = usage(adb)
    if detailed and processes:
        progress(0.7, t("Measuring what is using memory"))
        facts.top_memory = parsers.memory_by_process(adb.shell("dumpsys meminfo", timeout=60))
    return facts
