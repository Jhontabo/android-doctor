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


class AdbError(RuntimeError):
    """Error de adb con un mensaje apto para mostrar al usuario."""


class DeviceLost(AdbError):
    """El teléfono se desconectó y no volvió a tiempo."""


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
        raise AdbError(f"ANDROID_DOCTOR_ADB apunta a un archivo que no existe: {explicit}")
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
        "No encuentro adb. Instala las 'platform-tools' de Android: "
        "https://developer.android.com/tools/releases/platform-tools"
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
            raise AdbError(f"El teléfono no respondió en {timeout:g} segundos.") from exc
        except OSError as exc:
            raise AdbError(f"No pude ejecutar adb: {exc}") from exc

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
                "No hay ningún teléfono disponible.\n"
                "  1. Conéctalo con un cable de datos y desbloquéalo.\n"
                "  2. Activa 'Depuración por USB' en Opciones para desarrolladores.\n"
                "  3. Si ya estaba activa, apágala y enciéndela, y reconecta el cable en otro puerto.\n"
                "  4. Si sigue igual, ejecuta 'adb kill-server' y vuelve a intentarlo."
            )
        ready = [d for d in devices if d.state == "device"]
        if not ready:
            if any(d.state == "unauthorized" for d in devices):
                raise AdbError("Desbloquea el teléfono y acepta el aviso '¿Permitir depuración por USB?'.")
            raise AdbError(
                f"El teléfono aparece como '{devices[0].state}'. Reconecta el cable o apaga y "
                "enciende la depuración por USB."
            )
        if len(ready) > 1:
            serials = ", ".join(d.serial for d in ready)
            raise AdbError(f"Hay varios teléfonos conectados. Elige uno con --serial: {serials}")
        self.serial = ready[0].serial

    def wait(self) -> None:
        try:
            result = self._run(["wait-for-device"], timeout=self.reconnect_timeout)
        except AdbError as exc:
            raise DeviceLost("El teléfono se desconectó y no volvió. Revisa el cable.") from exc
        if result.returncode != 0:
            raise DeviceLost("El teléfono se desconectó y no volvió. Revisa el cable.")

    def shell(self, command: str, timeout: float = 30, check: bool = False, retries: int = 2) -> str:
        """Ejecuta un comando en el teléfono y devuelve su salida estándar."""
        for attempt in range(retries + 1):
            result = self._run(["shell", command], timeout=timeout)
            if result.returncode != 0 and is_disconnect(result.stderr):
                if attempt == retries:
                    raise DeviceLost("La conexión se corta una y otra vez. Prueba otro cable o puerto.")
                self.wait()
                continue
            if check and result.returncode != 0:
                detail = (result.stderr or result.stdout).strip().splitlines()
                raise AdbError(detail[-1] if detail else "El comando falló sin dar detalles.")
            return result.stdout.replace("\r\n", "\n")
        raise AssertionError("inalcanzable")
