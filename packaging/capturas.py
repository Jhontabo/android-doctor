"""Genera los pantallazos del README con un teléfono simulado (solo Windows).

Uso: python packaging/capturas.py    Requiere: pip install -e ".[dev]" pillow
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

from android_doctor import gui  # noqa: E402

OUT = ROOT / "docs" / "capturas"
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


def main():
    OUT.mkdir(parents=True, exist_ok=True)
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
        ImageGrab.grab(window=int(root.wm_frame(), 16)).save(OUT / f"{name}.png", optimize=True)

    window.theme.set("Claro")
    window._change_theme("Claro")
    pump()
    shot("inicio")
    window.examine()
    pump()
    shot("propuesta-claro")
    window.theme.set("Oscuro")
    window._change_theme("Oscuro")
    pump()
    shot("propuesta-oscuro")
    window.apply()
    pump()
    shot("confirmar")
    window.accept_button.invoke()
    pump(1.8, until_idle=False)
    shot("progreso")
    pump()
    shot("listo")
    root.destroy()


main()
