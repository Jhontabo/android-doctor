"""Genera los pantallazos del README y de la web con un teléfono simulado.

Uso: python packaging/screenshots.py [en es]    Requiere: pip install -e ".[dev]"
Funciona en Windows, macOS y Linux, también sin pantalla: Qt dibuja la ventana en memoria.
"""

import math
import os
import random
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
os.environ["ANDROID_DOCTOR_HOME"] = tempfile.mkdtemp()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from conftest import FakePhone  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from android_doctor import gui, i18n, monitor  # noqa: E402

APPS = "com.google.android.videos com.google.android.music com.motorola.genie com.motorola.demo com.android.egg"


class DemoPhone(FakePhone):
    def __init__(self):
        super().__init__()
        self.enabled |= set(APPS.split())
        self.enabled -= {"com.miui.analytics", "com.example.game"}
        self.props["ro.product.model"] = "moto g(8) play"

    def _monitor(self):
        """Valores que suben y bajan sin patrón, para que las gráficas del pantallazo se vean vivas."""
        n = self.readings
        self.readings += 1
        noise = random.Random(n)  # siempre los mismos valores: los pantallazos no cambian entre corridas
        wave = math.sin(n / 6) + 0.4 * math.sin(n / 1.9)
        self.busy = getattr(self, "busy", 1000) + round(24 + 10 * wave + noise.uniform(-6, 6))
        self.idle = getattr(self, "idle", 9000) + 70
        self.down = getattr(self, "down", 5000) + round(150000 * (1.4 + wave) + noise.uniform(0, 80000))
        self.up = getattr(self, "up", 700) + round(15000 * (1.2 + math.cos(n / 5)) + noise.uniform(0, 5000))
        available = round(730076 + 50000 * math.sin(n / 9) + noise.uniform(-8000, 8000))
        temperature = round(310 + n / 8 + noise.uniform(-1, 1))
        text = super()._monitor()
        text = re.sub(r"cpu  \d+ 0 0 \d+", f"cpu  {self.busy} 0 0 {self.idle}", text)
        text = re.sub(r"wlan0: \d+ (.*?) \d+ 5", rf"wlan0: {self.down} \1 {self.up} 5", text)
        text = re.sub(r"MemAvailable: +\d+", f"MemAvailable:     {available}", text)
        return text.replace("temperature: 314", f"temperature: {temperature}")

    def _monitor(self):
        """Valores que suben y bajan sin patrón, para que las gráficas del pantallazo se vean vivas."""
        n = self.readings
        self.readings += 1
        noise = random.Random(n)  # siempre los mismos valores: los pantallazos no cambian entre corridas
        wave = math.sin(n / 6) + 0.4 * math.sin(n / 1.9)
        self.busy = getattr(self, "busy", 1000) + round(24 + 10 * wave + noise.uniform(-6, 6))
        self.idle = getattr(self, "idle", 9000) + 70
        self.down = getattr(self, "down", 5000) + round(150000 * (1.4 + wave) + noise.uniform(0, 80000))
        self.up = getattr(self, "up", 700) + round(15000 * (1.2 + math.cos(n / 5)) + noise.uniform(0, 5000))
        available = round(730076 + 50000 * math.sin(n / 9) + noise.uniform(-8000, 8000))
        temperature = round(310 + n / 8 + noise.uniform(-1, 1))
        text = super()._monitor()
        text = re.sub(r"cpu  \d+ 0 0 \d+", f"cpu  {self.busy} 0 0 {self.idle}", text)
        text = re.sub(r"wlan0: \d+ (.*?) \d+ 5", rf"wlan0: {self.down} \1 {self.up} 5", text)
        text = re.sub(r"MemAvailable: +\d+", f"MemAvailable:     {available}", text)
        return text.replace("temperature: 314", f"temperature: {temperature}")

    def _answer(self, command):
        if self._changes(command):
            time.sleep(0.35)  # para poder retratar el progreso
        return super()._answer(command)


def capture(app, code):
    folder = ROOT / "docs" / "screenshots" / code
    folder.mkdir(parents=True, exist_ok=True)
    i18n.set_language(code)
    phone = DemoPhone()
    window = gui.Window(connector=lambda: phone)
    window.show()

    def pump(seconds=0.5, until_idle=True):
        end = time.monotonic() + seconds
        while time.monotonic() < end or (until_idle and window.busy):
            app.processEvents()
            time.sleep(0.01)

    def shot(name):
        app.processEvents()
        window.grab().save(str(folder / f"{name}.png"))

    window._change_theme("light")
    pump()
    shot("start")
    window.examine()
    pump()
    shot("light")
    window._change_theme("dark")
    pump()
    shot("dark")
    window._open(gui.OPTIMIZE)
    pump(0.2)
    shot("optimize")
    window.apply()
    pump(0.2)
    shot("confirm")
    window.accept_button.click()
    pump(1.8, until_idle=False)
    shot("progress")
    pump()
    shot("done")
    monitor.WARMUP = 0
    window.start_monitor(interval=0.1)
    pump(10)  # unas 40 lecturas: las gráficas llenan su ancho
    # El pantallazo lee cada 0,1 s para no tardar; la ventana de verdad lee cada 2 s.
    window._status(i18n.t("Live · every {seconds} s", seconds=f"{monitor.DEFAULT_INTERVAL:g}"), "pill")
    shot("monitor")
    window.stop_monitor(restore=False)
    window.close()


app = QApplication.instance() or QApplication([])
app.setStyle("Fusion")
for code in sys.argv[1:] or ("en", "es"):
    capture(app, code)
