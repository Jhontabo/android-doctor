"""Genera los pantallazos del README con un teléfono simulado (solo Windows).

Uso: python packaging/screenshots.py [en es]    Requiere: pip install -e ".[dev]" pillow
"""

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
os.environ["ANDROID_DOCTOR_HOME"] = tempfile.mkdtemp()

import customtkinter as ctk  # noqa: E402
from conftest import FakePhone  # noqa: E402
from PIL import ImageGrab  # noqa: E402

from android_doctor import gui, i18n  # noqa: E402

APPS = "com.google.android.videos com.google.android.music com.motorola.genie com.motorola.demo com.android.egg"


class DemoPhone(FakePhone):
    def __init__(self):
        super().__init__()
        self.enabled |= set(APPS.split())
        self.enabled -= {"com.miui.analytics", "com.example.game"}

    def _answer(self, command):
        if command.startswith("getprop"):
            return "motorola\nmoto g(8) play\n10\n2021-10-01\n"
        if self._changes(command):
            time.sleep(0.35)  # para poder retratar el progreso
        return super()._answer(command)


def capture(code):
    folder = ROOT / "docs" / "screenshots" / code
    folder.mkdir(parents=True, exist_ok=True)
    i18n.set_language(code)
    root = ctk.CTk()
    phone = DemoPhone()
    window = gui.Window(root, connector=lambda: phone)

    def pump(seconds=0.7, until_idle=True):
        end = time.monotonic() + seconds
        while time.monotonic() < end or (until_idle and window.busy):
            root.update()
            time.sleep(0.01)

    def shot(name):
        root.update()
        ImageGrab.grab(window=int(root.wm_frame(), 16)).save(folder / f"{name}.png", optimize=True)

    def theme(name):
        window.theme.set(i18n.t(gui.THEMES[name]))
        window._change_theme(name)

    theme("light")
    pump()
    shot("start")
    theme("dark")
    window.start_monitor()
    pump(4)
    shot("monitor")
    window.stop_monitor()
    theme("light")
    window.examine()
    pump()
    shot("light")
    theme("dark")
    pump()
    shot("dark")
    window.apply()
    pump()
    shot("confirm")
    window.accept_button.invoke()
    pump(1.8, until_idle=False)
    shot("progress")
    pump()
    shot("done")
    root.destroy()


for code in sys.argv[1:] or ("en", "es"):
    capture(code)
