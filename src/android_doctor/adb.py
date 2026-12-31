"""Conexión con el teléfono mediante adb.

Los cables fallan. Todo comando que se corta por desconexión se reintenta
cuando el teléfono vuelve, así que los comandos que se envíen deben poder
repetirse sin efectos adicionales.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .i18n import t

PLATFORM_TOOLS = "https://developer.android.com/tools/releases/platform-tools"


class AdbError(RuntimeError):
    """Error de adb con un mensaje apto para mostrar al usuario."""


class DeviceLost(AdbError):
    """El teléfono se desconectó y no volvió a tiempo."""


class NoAnswer(AdbError):
    """Se agotó la espera. El comando pudo terminar en el teléfono de todos modos."""


@dataclass(frozen=True)
class Device:
    serial: str
    state: str


_LOST_MARKERS = (
    "no devices/emulators found",
    "device offline",
    "device not found",
    "error: closed",
    "device still authorizing",
)


def is_disconnect(stderr: str) -> bool:
    text = stderr.lower()
    if any(marker in text for marker in _LOST_MARKERS):
        return True
    return "device '" in text and "not found" in text


def find_adb() -> str:
    """Busca adb en ANDROID_DOCTOR_ADB, en el PATH y en el SDK de Android."""
    explicit = os.environ.get("ANDROID_DOCTOR_ADB")
    if explicit:
        if Path(explicit).is_file():
            return explicit
        raise AdbError(t("ANDROID_DOCTOR_ADB points to a file that does not exist: {path}", path=explicit))
    found = shutil.which("adb")
    if found:
        return found
    name = "adb.exe" if os.name == "nt" else "adb"
    roots = [os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT")]
    if os.environ.get("LOCALAPPDATA"):
        roots.append(str(Path(os.environ["LOCALAPPDATA"]) / "Android" / "Sdk"))
    roots += [str(Path.home() / "Library/Android/sdk"), str(Path.home() / "Android/Sdk")]
    for root in filter(None, roots):
        candidate = Path(root) / "platform-tools" / name
        if candidate.is_file():
            return str(candidate)
    raise AdbError(
        t("I can't find adb. Install the Android platform-tools: {url}", url=PLATFORM_TOOLS)
    )


class Adb:
    def __init__(self, path: str, serial: str | None = None, reconnect_timeout: int = 60):
        self.path = path
        self.serial = serial
        self.reconnect_timeout = reconnect_timeout

    def _run(self, args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
        command = [self.path]
        if self.serial:
            command += ["-s", self.serial]
        try:
            return subprocess.run(
                command + args,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                # Evita que la ventana gráfica abra una consola por cada comando.
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as exc:
            raise NoAnswer(t("The phone did not respond within {seconds} seconds.", seconds=f"{timeout:g}")) from exc
        except OSError as exc:
            raise AdbError(t("I could not run adb: {error}", error=exc)) from exc

    def devices(self) -> list[Device]:
        result = self._run(["devices"], timeout=20)
        devices = []
        for line in result.stdout.splitlines()[1:]:
            parts = line.split("\t")
            if len(parts) == 2:
                devices.append(Device(parts[0].strip(), parts[1].strip()))
        return devices

    def connect(self) -> None:
        """Elige el teléfono, o explica qué falta para poder usarlo."""
        devices = self.devices()
        if self.serial:
            devices = [d for d in devices if d.serial == self.serial]
        if not devices:
            raise AdbError(
                t(
                    "No phone is available.\n"
                    "  1. Connect it with a data cable and unlock it.\n"
                    "  2. Turn on 'USB debugging' in Developer options.\n"
                    "  3. If it was already on, turn it off and on again, and try another port.\n"
                    "  4. If nothing changes, run 'adb kill-server' and try again."
                )
            )
        ready = [d for d in devices if d.state == "device"]
        if not ready:
            if any(d.state == "unauthorized" for d in devices):
                raise AdbError(t("Unlock the phone and accept the 'Allow USB debugging?' prompt."))
            raise AdbError(
                t(
                    "The phone shows up as '{state}'. Reconnect the cable, or turn USB debugging off and on.",
                    state=devices[0].state,
                )
            )
        if len(ready) > 1:
            serials = ", ".join(d.serial for d in ready)
            raise AdbError(t("Several phones are connected. Choose one with --serial: {serials}", serials=serials))
        self.serial = ready[0].serial

    def wait(self) -> None:
        try:
            result = self._run(["wait-for-device"], timeout=self.reconnect_timeout)
        except AdbError as exc:
            raise DeviceLost(t("The phone was disconnected and did not come back. Check the cable.")) from exc
        if result.returncode != 0:
            raise DeviceLost(t("The phone was disconnected and did not come back. Check the cable."))

    def shell(self, command: str, timeout: float = 30, check: bool = False, retries: int = 2) -> str:
        """Ejecuta un comando en el teléfono y devuelve su salida estándar."""
        for attempt in range(retries + 1):
            result = self._run(["shell", command], timeout=timeout)
            if result.returncode != 0 and is_disconnect(result.stderr):
                if attempt == retries:
                    raise DeviceLost(t("The connection keeps dropping. Try another cable or port."))
                self.wait()
                continue
            if check and result.returncode != 0:
                detail = (result.stderr or result.stdout).strip().splitlines()
                raise AdbError(detail[-1] if detail else t("The command failed without giving details."))
            return result.stdout.replace("\r\n", "\n")
        raise AssertionError("inalcanzable")
