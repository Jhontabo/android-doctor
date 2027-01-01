"""Monitor en vivo. Solo lee el teléfono, nunca lo modifica.

Cada lectura es un único comando de adb con datos que el sistema ya tiene a
mano: nada de `dumpsys meminfo` ni de medir apps una por una, que tardan
varios segundos. La CPU y la red se calculan con la diferencia entre dos
lecturas, así que el monitor guarda la anterior.

Si un dato no existe en un teléfono, queda en None y no se muestra.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache

from . import catalog, parsers
from .adb import Adb
from .diagnosis import gigabytes
from .i18n import N_, decimal, t

# Cada parte empieza con `echo ::nombre`. 2>/dev/null: si algo falta, la parte queda vacía.
COMMAND = "; ".join(
    (
        "echo ::memory; cat /proc/meminfo 2>/dev/null",
        "echo ::cpu; head -n 1 /proc/stat 2>/dev/null",
        "echo ::battery; dumpsys battery 2>/dev/null",
        "echo ::storage; df -k /data 2>/dev/null",
        "echo ::network; cat /proc/net/dev 2>/dev/null",
        "echo ::uptime; cat /proc/uptime 2>/dev/null",
        "echo ::app; dumpsys activity activities 2>/dev/null | grep -E 'ResumedActivity'",
    )
)

DEFAULT_INTERVAL = 2.0  # segundos
WARMUP = 1.0  # espera entre las dos primeras lecturas, para tener CPU y red desde el inicio


@dataclass(frozen=True)
class Reading:
    battery_level: int | None = None
    battery_temp: float | None = None  # °C
    battery_status: str | None = None  # charging, discharging, not_charging, full
    power_source: str | None = None  # ac, usb, wireless, dock
    battery_voltage: float | None = None  # V
    cpu_percent: int | None = None
    ram_total: int | None = None  # KB
    ram_used: int | None = None
    storage_used: int | None = None  # KB
    storage_free: int | None = None
    download: int | None = None  # bytes por segundo
    upload: int | None = None
    app: str | None = None  # paquete en primer plano
    uptime: int | None = None  # segundos


@dataclass(frozen=True)
class Gauge:
    """Una fila del monitor, lista para mostrar."""

    key: str
    label: str
    value: str
    detail: str = ""
    fraction: float | None = None  # para dibujar una barra, de 0 a 1
    alert: bool = False  # vale la pena mirarlo: batería baja, muy caliente, casi lleno


HOT = 42  # °C, el mismo límite del diagnóstico
FULL = 0.9
STORAGE_FULL = 0.85  # igual que la recomendación de liberar espacio


def phone_name(adb: Adb) -> str:
    names = adb.shell("getprop ro.product.manufacturer; getprop ro.product.model", retries=0).split("\n")[:2]
    return " ".join(name.strip() for name in names if name.strip())


class Monitor:
    def __init__(
        self,
        adb: Adb,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] | None = None,
        warmup: float | None = None,
    ):
        self.adb = adb
        self.clock = clock
        self.sleep = sleep or time.sleep
        self.warmup = WARMUP if warmup is None else warmup
        self._cpu: tuple[int, int] | None = None
        self._network: tuple[int, int] | None = None
        self._when: float | None = None

    def reset(self) -> None:
        """Olvida la lectura anterior, por ejemplo tras una desconexión."""
        self._cpu = self._network = self._when = None

    def _sample(self) -> tuple[dict[str, str], float]:
        # Sin reintentos: si se desconecta, el monitor lo avisa en la siguiente vuelta.
        output = self.adb.shell(COMMAND, timeout=15, retries=0)
        return parsers.sections(output), self.clock()

    def read(self) -> Reading:
        if self._when is None:
            self._remember(*self._sample())
            self.sleep(self.warmup)
        parts, now = self._sample()
        cpu = parsers.cpu_ticks(parts.get("cpu", ""))
        network = parsers.network_bytes(parts.get("network", ""))
        cpu_percent = download = upload = None
        if cpu and self._cpu and cpu[1] > self._cpu[1] and cpu[0] >= self._cpu[0]:
            cpu_percent = round(100 * (cpu[0] - self._cpu[0]) / (cpu[1] - self._cpu[1]))
        elapsed = now - self._when if self._when is not None else 0
        if network and self._network and elapsed > 0:
            received, sent = (new - old for new, old in zip(network, self._network, strict=True))
            if received >= 0 and sent >= 0:  # el contador se reinicia si cambia la red
                download, upload = round(received / elapsed), round(sent / elapsed)
        self._cpu, self._network, self._when = cpu, network, now

        memory = parsers.meminfo(parts.get("memory", ""))
        storage = parsers.df(parts.get("storage", ""))
        text = parts.get("battery", "")
        battery = parsers.battery(text)
        total, available = memory.get("MemTotal"), memory.get("MemAvailable")
        return Reading(
            battery_level=battery.get("level"),
            battery_temp=battery["temperature"] / 10 if "temperature" in battery else None,
            battery_status=parsers.battery_status(text),
            power_source=parsers.power_source(text),
            battery_voltage=parsers.battery_voltage(text),
            cpu_percent=min(cpu_percent, 100) if cpu_percent is not None else None,
            ram_total=total,
            ram_used=total - available if total and available is not None else None,
            storage_used=storage[0] if storage else None,
            storage_free=storage[1] if storage else None,
            download=download,
            upload=upload,
            app=parsers.resumed_package(parts.get("app", "")),
            uptime=parsers.uptime(parts.get("uptime", "")),
        )

    def _remember(self, parts: dict[str, str], now: float) -> None:
        self._cpu = parsers.cpu_ticks(parts.get("cpu", ""))
        self._network = parsers.network_bytes(parts.get("network", ""))
        self._when = now


# --- Presentación ------------------------------------------------------------

STATUS_NAMES = {
    "charging": N_("Charging"),
    "discharging": N_("On battery"),
    "not_charging": N_("Plugged in, not charging"),
    "full": N_("Full"),
}
SOURCE_NAMES = {"ac": N_("charger"), "usb": N_("USB"), "wireless": N_("wireless charger"), "dock": N_("dock")}


# Apps que casi todos usan y que el catálogo no nombra, porque nunca se ofrecen.
APP_NAMES = {
    "com.whatsapp": "WhatsApp",
    "com.whatsapp.w4b": "WhatsApp Business",
    "com.android.chrome": "Chrome",
    "com.google.android.youtube": "YouTube",
    "com.google.android.gm": "Gmail",
    "com.google.android.apps.maps": "Google Maps",
    "com.android.vending": "Play Store",
}


@cache
def _catalog_names() -> dict[str, str]:
    return {entry.id: entry.name for entry in catalog.load()}


def app_name(package: str) -> str | None:
    """Nombre visible si se conoce. Android no lo da por adb."""
    name = APP_NAMES.get(package) or catalog.COMMON_NAMES.get(package)
    if name:
        return name
    known = _catalog_names().get(package)
    return t(known) if known else None


def speed(bytes_per_second: int) -> str:
    if bytes_per_second >= 1024 * 1024:
        return f"{decimal(bytes_per_second / 1024 / 1024)} MB/s"
    if bytes_per_second >= 1024:
        return f"{round(bytes_per_second / 1024)} KB/s"
    return f"{bytes_per_second} B/s"


def duration(seconds: int) -> str:
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    if days:
        return t("{days} d {hours} h", days=days, hours=hours)
    if hours:
        return t("{hours} h {minutes} min", hours=hours, minutes=minutes)
    return t("{minutes} min", minutes=minutes)


def gauges(reading: Reading) -> list[Gauge]:
    """Las filas que tienen dato, en el orden en que se muestran."""
    rows: list[Gauge] = []
    if reading.battery_level is not None:
        detail = ""
        if reading.battery_status:
            detail = t(STATUS_NAMES[reading.battery_status])
            if reading.power_source and reading.battery_status != "discharging":
                detail = t("{state} ({source})", state=detail, source=t(SOURCE_NAMES[reading.power_source]))
        if reading.battery_voltage:
            detail = " · ".join(filter(None, (detail, f"{decimal(reading.battery_voltage)} V")))
        level = reading.battery_level
        low = level <= 15 and reading.battery_status == "discharging"
        rows.append(Gauge("battery", t("Battery"), f"{level}%", detail, level / 100, low))
    if reading.battery_temp is not None:
        value = f"{decimal(reading.battery_temp)} °C"
        hot = reading.battery_temp >= HOT
        detail = t("Battery, too hot") if hot else t("Battery")
        rows.append(Gauge("temperature", t("Temperature"), value, detail, alert=hot))
    if reading.cpu_percent is not None:
        share = reading.cpu_percent / 100
        rows.append(Gauge("cpu", t("CPU"), f"{reading.cpu_percent}%", t("All cores"), share, share >= FULL))
    if reading.ram_total and reading.ram_used is not None:
        share = reading.ram_used / reading.ram_total
        detail = t("{used} of {total}", used=gigabytes(reading.ram_used), total=gigabytes(reading.ram_total))
        rows.append(Gauge("ram", t("RAM in use"), f"{round(100 * share)}%", detail, share, share >= FULL))
    if reading.storage_used is not None and reading.storage_free is not None:
        total = reading.storage_used + reading.storage_free
        if total:
            share = reading.storage_used / total
            detail = t("{free} free", free=gigabytes(reading.storage_free))
            alert = share >= STORAGE_FULL
            rows.append(Gauge("storage", t("Storage used"), f"{round(100 * share)}%", detail, share, alert))
    if reading.download is not None and reading.upload is not None:
        detail = t("down · {up} up", up=speed(reading.upload))
        rows.append(Gauge("network", t("Network"), speed(reading.download), detail))
    if reading.app:
        name = app_name(reading.app)
        rows.append(Gauge("app", t("Open app"), name or reading.app, reading.app if name else ""))
    if reading.uptime is not None:
        rows.append(Gauge("uptime", t("On for"), duration(reading.uptime), t("Since it was last restarted")))
    return rows


def as_dict(reading: Reading) -> dict[str, object]:
    """Para agentes de IA: solo los datos que el teléfono dio, con unidades en el nombre."""
    values = {
        "battery_percent": reading.battery_level,
        "battery_temperature_c": reading.battery_temp,
        "battery_status": reading.battery_status,
        "power_source": reading.power_source,
        "battery_voltage_v": reading.battery_voltage,
        "cpu_percent": reading.cpu_percent,
        "ram_total_mb": reading.ram_total // 1024 if reading.ram_total else None,
        "ram_used_mb": reading.ram_used // 1024 if reading.ram_used is not None else None,
        "storage_used_mb": reading.storage_used // 1024 if reading.storage_used is not None else None,
        "storage_free_mb": reading.storage_free // 1024 if reading.storage_free is not None else None,
        "download_bytes_per_second": reading.download,
        "upload_bytes_per_second": reading.upload,
        "foreground_app": reading.app,
        "uptime_seconds": reading.uptime,
    }
    return {key: value for key, value in values.items() if value is not None}
