"""Teléfono simulado. Ninguna prueba habla con un teléfono de verdad."""

import re
import shlex
import subprocess

import pytest

from android_doctor import i18n
from android_doctor.adb import DeviceLost

SERIAL = "FAKE0001"


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    def forbidden(*args, **kwargs):
        raise AssertionError("Una prueba intentó ejecutar un programa real")

    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setenv("ANDROID_DOCTOR_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("ANDROID_DOCTOR_LANG", "es")
    i18n.set_language("es")


class FakePhone:
    """Imita lo justo de un teléfono: recuerda apps, ajustes y permisos."""

    def __init__(self):
        self.serial = SERIAL
        self.enabled = {
            "com.google.android.gms", "com.whatsapp", "com.facebook.services", "com.facebook.lite",
            "com.google.android.youtube", "com.motorola.help", "com.google.android.apps.maps",
            "com.launcher.nice", "com.example.game", "com.nequi.MobileApp", "com.miui.analytics",
        }
        self.disabled = set()
        self.third = {"com.whatsapp", "com.facebook.lite", "com.launcher.nice", "com.example.game", "com.nequi.MobileApp"}
        self.settings = {("global", "window_animation_scale"): "1.0", ("system", "font_scale"): "1.0"}
        self.appops = {}
        self.density = None
        self.log = []
        self.lose_after = None  # se desconecta tras N cambios
        self.launch_ms = 1000
        self.readings = 0  # lecturas del monitor
        self.offline = False  # cable suelto
        self.calls = 0
        self.props = {
            "ro.product.manufacturer": "motorola", "ro.product.model": "moto test",
            "ro.build.version.release": "10", "ro.build.version.security_patch": "2021-10-01",
        }

    def connect(self):
        pass

    def snapshot(self):
        return (frozenset(self.enabled), frozenset(self.disabled), dict(self.settings), dict(self.appops), self.density)

    def shell(self, command, timeout=30, check=False, retries=2):
        self.calls += 1  # llamadas a adb, no comandos: una llamada puede llevar varios
        self.log.append(command)
        if self.offline:
            raise DeviceLost("desconectado")
        command = command.removesuffix(" 2>&1")
        if self._changes(command) and self.lose_after is not None:
            if self.lose_after == 0:
                raise DeviceLost("desconectado")
            self.lose_after -= 1
        return self._answer(command)

    def _batch(self, command):
        """Responde cada parte como si fuera una llamada aparte, y la anota para las pruebas."""
        answer = []
        for part in command.removeprefix("echo ::").split("; echo ::"):
            name, _, read = part.partition("; ")
            read = read.removesuffix(" 2>/dev/null")
            self.log.append(read)
            answer.append(f"::{name}\n{self._answer(read)}")
        return "\n".join(answer)

    @staticmethod
    def _changes(command):
        return re.match(r"pm (disable|enable|uninstall|trim)|settings (put|delete)|wm density \S|cmd appops set", command)

    def _monitor(self):
        """Salida del comando del monitor. Cada lectura suma CPU y tráfico, como un teléfono de verdad."""
        n = self.readings
        self.readings += 1
        busy, idle = 1000 + 30 * n, 9000 + 70 * n  # 30% de CPU entre lecturas
        return (
            "::memory\nMemTotal:        1846936 kB\nMemAvailable:     730076 kB\n"
            f"::cpu\ncpu  {busy} 0 0 {idle} 0 0 0 0 0 0\n"
            "::battery\nCurrent Battery Service state:\n  AC powered: false\n  USB powered: true\n"
            "  status: 2\n  health: 2\n  level: 47\n  voltage: 4012\n  temperature: 314\n"
            "::storage\nFilesystem 1K-blocks Used Available Use% Mounted on\n"
            "/dev/block/x 22723564 19900000 2500000  89% /data\n"
            "::network\nInter-|   Receive |  Transmit\n face |bytes packets errs drop fifo frame compressed multicast|bytes\n"
            f"    lo: 999999 1 0 0 0 0 0 0 999999 1 0 0 0 0 0 0\n"
            f" wlan0: {5000 + 204800 * n} 10 0 0 0 0 0 0 {700 + 10240 * n} 5 0 0 0 0 0 0\n"
            "::uptime\n11520.33 40000.10\n"
            "::app\n    topResumedActivity=ActivityRecord{1a2b u0 com.whatsapp/.HomeActivity t42}\n"
        )

    def _answer(self, command):
        if command.startswith("echo ::memory"):
            return self._monitor()
        if command.startswith("echo ::"):  # varias lecturas juntas (facts.batch)
            return self._batch(command)
        command = command.removesuffix(" | grep appLaunchCount")  # todas las filas simuladas la llevan
        words = shlex.split(command)
        if command.startswith("getprop"):
            return "".join(f"{self.props.get(name, '')}\n" for name in re.findall(r"getprop ([\w.]+)", command))
        if command == "cat /proc/meminfo":
            return "MemTotal:        1846936 kB\nMemAvailable:     730076 kB\n"
        if command == "df -k /data":
            return "Filesystem 1K-blocks Used Available Use% Mounted on\n/dev/block/x 22723564 19900000 2500000  89% /data\n"
        if command == "dumpsys battery":
            return "  level: 47\n  temperature: 314\n  health: 2\n"
        if command.startswith("date"):
            return "2026-12-31\n"
        if command.startswith("cat /sys/class/power_supply"):
            return "1263\n"
        if command.startswith("pm list packages") and "--user 0" not in command:
            return ""  # con perfil de trabajo, Android responde solo un error
        if command == "pm list packages --user 0 -e":
            return "".join(f"package:{p}\n" for p in sorted(self.enabled))
        if command == "pm list packages --user 0 -3":
            return "".join(f"package:{p}\n" for p in sorted(self.third))
        if "category.HOME" in command:
            return "priority=0 isDefault=true\ncom.launcher.nice/.Home\n"
        if "category.LAUNCHER" in command:
            return f"priority=0\n{words[-1]}/.Main\n"
        if command.startswith("am start"):
            return f"Status: ok\nLaunchState: COLD\nTotalTime: {self.launch_ms}\n"
        if command == "dumpsys usagestats":
            row = '  package={} totalTimeUsed="1" lastTimeUsed="{} 10:00:00" appLaunchCount={} \n'
            return (
                row.format("com.google.android.youtube", "2026-12-30", 5)
                + row.format("com.example.game", "2026-06-01", 2)
                + row.format("com.motorola.help", "2026-12-31", 0)
            )
        if words[:2] == ["pm", "disable-user"]:
            self.enabled.discard(words[-1])
            self.disabled.add(words[-1])
            return f"Package {words[-1]} new state: disabled-user\n"
        if words[:2] == ["pm", "enable"]:
            self.disabled.discard(words[-1])
            self.enabled.add(words[-1])
            return f"Package {words[-1]} new state: enabled\n"
        if words[:2] == ["pm", "uninstall"]:
            for group in (self.enabled, self.disabled, self.third):
                group.discard(words[-1])
            return "Success\n"
        if words[:2] == ["settings", "get"]:
            return self.settings.get((words[2], words[3]), "null") + "\n"
        if words[:2] == ["settings", "put"]:
            self.settings[words[2], words[3]] = words[4]
        elif words[:2] == ["settings", "delete"]:
            self.settings.pop((words[2], words[3]), None)
        elif words[:3] == ["cmd", "appops", "get"]:
            mode = self.appops.get(words[3])
            return f"RUN_ANY_IN_BACKGROUND: {mode}\n" if mode else "No operations.\nDefault mode: allow\n"
        elif words[:3] == ["cmd", "appops", "set"]:
            if words[-1] == "default":
                self.appops.pop(words[3], None)
            else:
                self.appops[words[3]] = words[-1]
        elif words[:2] == ["wm", "density"]:
            if len(words) == 2:
                extra = f"Override density: {self.density}\n" if self.density else ""
                return "Physical density: 280\n" + extra
            self.density = None if words[2] == "reset" else words[2]
        return ""


@pytest.fixture
def phone():
    return FakePhone()
