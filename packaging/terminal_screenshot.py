"""Dibuja lo que muestra `android-doctor monitor` con el teléfono simulado de las pruebas.

Los valores son de prueba, no de un teléfono real. Funciona en cualquier sistema.
Uso: python packaging/terminal_screenshot.py [en es]    Requiere: pip install pillow
"""

import io
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
os.environ["ANDROID_DOCTOR_HOME"] = tempfile.mkdtemp()

from conftest import FakePhone  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from android_doctor import cli, i18n  # noqa: E402

BACKGROUND, TEXT, DIM, YELLOW, PROMPT = "#101012", "#e6e6eb", "#8e8e93", "#f0a848", "#4cc38a"
FONTS = ("DejaVuSansMono.ttf", "consola.ttf", "Menlo.ttc")
SCALE = 2  # nítido en pantallas de alta densidad


class DemoPhone(FakePhone):
    def _answer(self, command):
        if command.startswith("getprop"):
            return "motorola\nmoto g(8) play\n10\n2021-10-01\n"
        return super()._answer(command)


class Terminal(io.StringIO):
    def isatty(self):
        return True  # para que salgan los colores


def output(code: str) -> str:
    phone = DemoPhone()
    cli._connect = lambda args: phone  # el monitor espera 1 s de verdad, para que la red salga bien
    screen = Terminal()
    real, sys.stdout = sys.stdout, screen
    try:
        cli.main(["--lang", code, "monitor", "--count", "1"])
    finally:
        sys.stdout = real
    return screen.getvalue().replace("\033[H\033[J", "")


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for name in FONTS:
        try:
            return ImageFont.truetype(name.replace(".ttf", "-Bold.ttf") if bold else name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def draw(code: str) -> Image.Image:
    command = "android-doctor monitorear" if code == "es" else "android-doctor monitor"
    lines = [[(f"> {command}", PROMPT, False)], []]
    for raw in output(code).strip("\n").split("\n"):
        parts, color, bold = [], TEXT, False
        for piece in re.split(r"(\033\[[\d;]*m)", raw):
            codes = re.fullmatch(r"\033\[([\d;]*)m", piece)
            if not codes:
                if piece:
                    parts.append((piece, color, bold))
                continue
            for value in codes[1].split(";"):
                if value == "0":
                    color, bold = TEXT, False
                elif value == "1":
                    bold = True
                elif value == "2":
                    color = DIM
                elif value == "33":
                    color = YELLOW
        lines.append(parts)

    size = 15 * SCALE
    regular, heavy = font(size), font(size, True)
    step = regular.getlength("M")
    height = round(size * 1.55)
    columns = max(80, *(sum(len(text) for text, _, _ in line) for line in lines))  # mismo ancho en todos los idiomas
    pad = 28 * SCALE
    image = Image.new("RGB", (round(columns * step + 2 * pad), len(lines) * height + 2 * pad), BACKGROUND)
    pen = ImageDraw.Draw(image)
    for row, line in enumerate(lines):
        x = pad
        for text, color, bold in line:
            pen.text((x, pad + row * height), text, fill=color, font=heavy if bold else regular)
            x += len(text) * step
    return image


for code in sys.argv[1:] or ("en", "es"):
    i18n.set_language(code)
    folder = ROOT / "docs" / "screenshots" / code
    folder.mkdir(parents=True, exist_ok=True)
    draw(code).save(folder / "monitor-terminal.png", optimize=True)
