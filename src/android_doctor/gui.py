"""Interfaz gráfica con Qt (PySide6). Usa el mismo motor que los comandos de terminal.

El teléfono se consulta en un hilo aparte para no congelar la ventana. Ese
hilo nunca toca los controles: manda funciones a la ventana con una señal de
Qt, que las ejecuta en su propio hilo.

El aspecto (colores, hoja de estilos, iconos) está en gui_style.py.
"""

from __future__ import annotations

import gc
import threading
from collections import deque
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QCloseEvent, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QButtonGroup,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import i18n, settings
from .adb import Adb, AdbError, DeviceLost, NoAnswer, find_adb
from .advice import Advice, disclaimer, recommend
from .diagnosis import BAD, GOOD, HIGH_CYCLES, LEVEL_NAMES, LOW_RAM, WARN, Finding, diagnose, gigabytes, patch_age
from .facts import Facts, collect
from .gui_style import DARK, FONTS, LIGHT, Palette, icon, mix, pixmap, stylesheet
from .i18n import N_, decimal, t
from .measure import VERDICT_NAMES, compare, measure
from .monitor import DEFAULT_INTERVAL, Gauge, Monitor, Reading, gauges, phone_name
from .plan import PROFILE_NAMES, PROFILES, Action, app_actions, tuning_actions
from .session import DONE, Session

THEMES = {"system": N_("Auto"), "light": N_("Light"), "dark": N_("Dark")}
TABS = (N_("Preinstalled"), N_("Your apps"), N_("Settings"))
HOME, OPTIMIZE, LIVE, WORK = range(4)  # páginas
COLLECT_EVERY = 15  # lecturas del monitor entre limpiezas de memoria
HISTORY = 40  # puntos de cada gráfica del monitor

Progress = Callable[[float, str], None]


def connect() -> Adb:
    adb = Adb(find_adb())
    adb.connect()
    return adb


def load_theme() -> str:
    old = {"Automático": "system", "Claro": "light", "Oscuro": "dark"}  # versiones anteriores
    name = settings.load("theme") or old.get(settings.load("tema") or "")
    return name if name in THEMES else "system"


def count_text(count: int) -> str:
    return t("1 change") if count == 1 else t("{count} changes", count=count)


def system_is_dark() -> bool:
    hints = QApplication.styleHints()
    return hints is not None and hints.colorScheme() == Qt.ColorScheme.Dark


# --- Piezas pintadas a mano ---------------------------------------------------


class Check(QAbstractButton):
    """Casilla redonda con el color del acento."""

    def __init__(self, palette: Palette, checked: bool = False):
        super().__init__()
        self.palette_ = palette
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(22, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _: Any) -> None:
        p = self.palette_
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(1.5, 1.5, 19, 19)
        if self.isChecked():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p.accent))
            painter.drawRoundedRect(box, 7, 7)
            painter.drawPixmap(3, 3, pixmap("check", p.on_accent, 16, 3))
        else:
            painter.setPen(QPen(QColor(p.soft), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(box, 7, 7)


class Switch(QAbstractButton):
    """Interruptor de encendido y apagado, con su texto a la derecha."""

    def __init__(self, palette: Palette, text: str):
        super().__init__()
        self.palette_ = palette
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(32)

    def sizeHint(self) -> QSize:
        return QSize(52 + self.fontMetrics().horizontalAdvance(self.text()), 32)

    def paintEvent(self, _: Any) -> None:
        p = self.palette_
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(0, (self.height() - 22) / 2, 40, 22)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(p.accent if self.isChecked() else p.hover))
        painter.drawRoundedRect(track, 11, 11)
        knob = 16
        x = track.right() - knob - 3 if self.isChecked() else track.left() + 3
        painter.setBrush(QColor(p.on_accent if self.isChecked() else p.ink))
        painter.drawEllipse(QRectF(x, track.top() + 3, knob, knob))
        painter.setPen(QColor(p.ink if self.isEnabled() else p.soft))
        painter.drawText(QRectF(50, 0, self.width() - 50, self.height()), Qt.AlignmentFlag.AlignVCenter, self.text())


class Ring(QWidget):
    """Anillo de progreso. Al terminar muestra un símbolo grande."""

    def __init__(self, palette: Palette, size: int = 132):
        super().__init__()
        self.palette_ = palette
        self.fraction = 0.0
        self.text = ""
        self.color = palette.accent
        self.setFixedSize(size, size)

    def show_value(self, fraction: float, text: str, color: str | None = None) -> None:
        self.fraction, self.text = max(0.0, min(fraction, 1.0)), text
        self.color = color or self.palette_.accent
        self.update()

    def paintEvent(self, _: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = 10
        box = QRectF(width / 2 + 1, width / 2 + 1, self.width() - width - 2, self.height() - width - 2)
        painter.setPen(QPen(QColor(self.palette_.raised), width))
        painter.drawEllipse(box)
        if self.fraction:
            pen = QPen(QColor(self.color), width)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.drawArc(box, 90 * 16, -round(self.fraction * 360 * 16))
        font = QFont(self.font())
        font.setPixelSize(44 if len(self.text) <= 1 else 26)
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(QColor(self.color if len(self.text) <= 1 else self.palette_.ink))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text)


class Sparkline(QWidget):
    """Gráfica pequeña con los últimos valores del monitor."""

    def __init__(self, color: str):
        super().__init__()
        self.values: list[float] = []
        self.color = color
        self.setMinimumHeight(54)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_values(self, values: list[float], color: str) -> None:
        self.values, self.color = values, color
        self.update()

    def paintEvent(self, _: Any) -> None:
        if len(self.values) < 2:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        low, high = min(self.values), max(self.values)
        span = (high - low) or 1.0
        width, height = self.width(), self.height() - 4
        step = width / (HISTORY - 1)
        start = width - step * (len(self.values) - 1)  # los datos nuevos entran por la derecha
        points = [QPointF(start + i * step, 2 + height - (v - low) / span * (height - 6)) for i, v in
                  enumerate(self.values)]
        line = QPainterPath(points[0])
        for point in points[1:]:
            line.lineTo(point)
        area = QPainterPath(line)
        area.lineTo(points[-1].x(), self.height())
        area.lineTo(points[0].x(), self.height())
        area.closeSubpath()
        shade = QLinearGradient(0, 0, 0, self.height())
        shade.setColorAt(0, mix(self.color, 70))
        shade.setColorAt(1, mix(self.color, 0))
        painter.fillPath(area, QBrush(shade))
        pen = QPen(QColor(self.color), 2)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(line)
        painter.setBrush(QColor(self.color))
        painter.drawEllipse(points[-1], 3, 3)


class Meter(QWidget):
    """Barra fina de 0 a 1."""

    def __init__(self, palette: Palette):
        super().__init__()
        self.palette_ = palette
        self.fraction = 0.0
        self.color = palette.accent
        self.setFixedHeight(6)

    def set_value(self, fraction: float, color: str) -> None:
        self.fraction, self.color = max(0.0, min(fraction, 1.0)), color
        self.update()

    def paintEvent(self, _: Any) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.palette_.raised))
        painter.drawRoundedRect(QRectF(self.rect()), 3, 3)
        if self.fraction:
            painter.setBrush(QColor(self.color))
            painter.drawRoundedRect(QRectF(0, 0, self.width() * self.fraction, self.height()), 3, 3)


class Segmented(QFrame):
    """Botones de opción juntos, como las pestañas de un programa de escritorio."""

    changed = Signal(int)

    def __init__(self, items: list[str]):
        super().__init__()
        self.setProperty("kind", "segmented")
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(3, 3, 3, 3)
        self.row.setSpacing(2)
        self.set_items(items)
        self.group.idClicked.connect(self.changed.emit)

    def set_items(self, items: list[str]) -> None:
        current = max(self.group.checkedId(), 0)
        buttons = self.group.buttons()
        if len(buttons) == len(items):  # solo cambian los textos, como los contadores
            for old, text in zip(buttons, items, strict=True):
                old.setText(text)
            return
        for old in buttons:
            self.group.removeButton(old)
            discard(old)
        for number, text in enumerate(items):
            button = QPushButton(text)
            button.setProperty("kind", "segment")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(button, number)
            self.row.addWidget(button)
        self.set_index(min(current, len(items) - 1))

    @property
    def index(self) -> int:
        return self.group.checkedId()

    def set_index(self, index: int) -> None:
        button = self.group.button(index)
        if button:
            button.setChecked(True)

    def labels(self) -> list[str]:
        return [b.text() for b in self.group.buttons()]


def label(text: str, kind: str = "", wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    if kind:
        widget.setProperty("kind", kind)
    widget.setWordWrap(wrap)
    widget.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
    return widget


def frame(kind: str) -> QFrame:
    widget = QFrame()
    widget.setProperty("kind", kind)
    return widget


def button(text: str, command: Callable[[], None], main: bool = False) -> QPushButton:
    widget = QPushButton(text)
    if main:
        widget.setProperty("kind", "primary")
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(command)
    return widget


def decorate(widget: QPushButton, name: str, color: str, size: int = 16) -> None:
    """Pone un icono al botón, con aire entre el icono y el texto."""
    widget.setIcon(icon(name, color, size))
    widget.setIconSize(QSize(size, size))
    if not widget.text().startswith(" "):
        widget.setText("  " + widget.text())


def discard(widget: QWidget) -> None:
    """Quita un control ya. deleteLater solo lo borra cuando la ventana vuelve a su bucle de eventos."""
    widget.hide()
    widget.setParent(None)
    widget.deleteLater()


def clear(layout: Any) -> None:
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            discard(item.widget())
        elif item.layout():
            clear(item.layout())


class Bridge(QObject):
    """Lleva funciones de un hilo de trabajo al hilo de la ventana."""

    call = Signal(object)


# --- Ventana ------------------------------------------------------------------


class Window(QWidget):
    def __init__(self, connector: Callable[[], Adb] = connect):
        super().__init__()
        self.connector = connector
        self.bridge = Bridge()
        self.bridge.call.connect(lambda function: function())
        self.busy = False
        self.changing = False  # hay cambios a medias en el teléfono
        self.closing = False
        self.adb: Adb | None = None
        self.facts: Facts | None = None
        self.actions: list[list[Action]] = [[], [], []]
        self.tab = 0
        self.sheet: QWidget | None = None
        self.gc_holds = 0  # hilos vivos que no deben limpiar memoria
        self.watching: threading.Event | None = None  # monitor en marcha
        self.watch_id = 0  # descarta lecturas de un monitor ya detenido
        self.readings = 0
        self.tiles: dict[str, dict[str, Any]] = {}
        self.history: dict[str, deque[float]] = {}
        self.theme_name = load_theme()
        self.palette_ = self._palette()
        self.setWindowTitle("Android Doctor")
        self.resize(1120, 740)
        self.setMinimumSize(880, 600)
        font = QFont()
        font.setFamilies(list(FONTS))
        self.setFont(font)
        self.outer = QHBoxLayout(self)
        self.outer.setContentsMargins(0, 0, 0, 0)
        self.body: QWidget | None = None
        self._build()
        hints = QApplication.styleHints()
        if hints is not None:
            hints.colorSchemeChanged.connect(lambda _: self._follow_system())

    # --- Aspecto -----------------------------------------------------------

    def _palette(self) -> Palette:
        if self.theme_name == "system":
            return DARK if system_is_dark() else LIGHT
        return DARK if self.theme_name == "dark" else LIGHT

    def _follow_system(self) -> None:
        if self.theme_name == "system":
            self._change_theme("system")

    def _change_theme(self, name: str) -> None:
        self.theme_name = name
        settings.save("theme", name)
        hints = QApplication.styleHints()
        scheme = {"dark": Qt.ColorScheme.Dark, "light": Qt.ColorScheme.Light}.get(name, Qt.ColorScheme.Unknown)
        if hints is not None and hasattr(hints, "setColorScheme"):
            hints.setColorScheme(scheme)  # también la barra de título de Windows
        self.palette_ = self._palette()
        self._rebuild()

    def _change_language(self, code: str) -> None:
        """Vuelve a dibujar la ventana en otro idioma sin perder lo marcado."""
        if self.busy or code == i18n.language():
            return
        i18n.set_language(code)
        settings.save("language", code)
        page = self.pages.currentIndex()
        self._rebuild()
        if any(self.actions):
            # Los nombres de las apps también cambian de idioma.
            self.replan(keep_selection=True, page=page if page in (HOME, OPTIMIZE) else HOME)

    def _rebuild(self) -> None:
        profile, measuring, page = self._profile, self.measuring.isChecked(), self.pages.currentIndex()
        self.stop_monitor(restore=False)
        self._dismiss()
        self._build()
        self.profile.set_index(list(PROFILE_NAMES).index(profile))
        self.measuring.setChecked(measuring)
        self._open(page if page in (HOME, OPTIMIZE) else HOME)

    # --- Construcción -----------------------------------------------------

    def _build(self) -> None:
        if self.body is not None:
            self.outer.removeWidget(self.body)
            discard(self.body)
        # La hoja de estilos va en un contenedor nuevo cada vez: si se cambia en la ventana
        # antes de mostrarla, Qt a veces se queda con la anterior.
        self.body = QWidget()
        self.body.setObjectName("root")
        self.body.setStyleSheet(stylesheet(self.palette_))
        self.outer.addWidget(self.body)
        row = QHBoxLayout(self.body)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self._sidebar())
        self.pages = QStackedWidget()
        self.pages.setObjectName("pages")
        for page in (self._home(), self._optimize(), self._live(), self._working()):
            self.pages.addWidget(page)
        row.addWidget(self.pages, 1)
        self._show_home()
        self._show_list()
        self._open(HOME)

    def _sidebar(self) -> QWidget:
        p = self.palette_
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(232)
        column = QVBoxLayout(side)
        column.setContentsMargins(14, 20, 14, 16)
        column.setSpacing(4)
        brand = QHBoxLayout()
        logo = QLabel()
        logo.setFixedSize(26, 26)
        logo.setStyleSheet(f"background: {p.accent}; border-radius: 8px;")
        logo.setPixmap(pixmap("optimize", p.on_accent, 18, 2.4))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand.addWidget(logo)
        brand.addWidget(label("Android Doctor", "brand"))
        brand.addStretch()
        column.addLayout(brand)
        column.addSpacing(18)
        self.nav = QButtonGroup(self)
        self.nav_buttons: list[QPushButton] = []
        for page, (name, text) in enumerate(
            (("home", t("Home")), ("optimize", t("Optimize")), ("monitor", t("Live monitor")))
        ):
            item = QPushButton(text)
            item.setProperty("kind", "nav")
            item.setCheckable(True)
            decorate(item, name, p.accent, 18)
            item.setCursor(Qt.CursorShape.PointingHandCursor)
            self.nav.addButton(item, page)
            self.nav_buttons.append(item)
            column.addWidget(item)
        self.nav.idClicked.connect(self._navigate)
        column.addStretch()

        card = frame("phone")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(14, 12, 14, 12)
        inside.setSpacing(3)
        self.connection = label("", "small")
        self.phone = label(t("No phone examined yet"), "strong", wrap=True)
        self.phone_detail = label("", "small", wrap=True)
        for widget in (self.connection, self.phone, self.phone_detail):
            inside.addWidget(widget)
        self.connection.hide()
        self.phone_detail.hide()
        column.addWidget(card)
        column.addSpacing(10)

        themes = [t(name) for name in THEMES.values()]
        self.theme = Segmented(themes)
        self.theme.set_index(list(THEMES).index(self.theme_name))
        self.theme.changed.connect(lambda index: self._change_theme(list(THEMES)[index]))
        column.addWidget(self.theme)
        column.addSpacing(6)
        languages = i18n.available()
        codes = list(languages)
        if len(languages) <= 3:
            self.language: Segmented | QComboBox = Segmented(list(languages.values()))
            self.language.set_index(codes.index(i18n.language()))
            self.language.changed.connect(lambda index: self._change_language(codes[index]))
        else:
            self.language = QComboBox()
            self.language.addItems(list(languages.values()))
            self.language.setCurrentText(languages[i18n.language()])
            self.language.currentIndexChanged.connect(lambda index: self._change_language(codes[index]))
        column.addWidget(self.language)
        return side

    def _page(self) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        column = QVBoxLayout(page)
        column.setContentsMargins(32, 28, 32, 24)
        column.setSpacing(18)
        return page, column

    def _header(self, column: QVBoxLayout, title: str) -> tuple[QHBoxLayout, QLabel]:
        top = QHBoxLayout()
        texts = QVBoxLayout()
        texts.setSpacing(4)
        texts.addWidget(label(title, "title"))
        subtitle = label("", "soft", wrap=True)
        texts.addWidget(subtitle)
        top.addLayout(texts, 1)
        column.addLayout(top)
        return top, subtitle

    def _scroll(self) -> tuple[QScrollArea, QVBoxLayout]:
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inside = QWidget()
        column = QVBoxLayout(inside)
        column.setContentsMargins(0, 0, 6, 0)
        column.setSpacing(12)
        area.setWidget(inside)
        return area, column

    def _home(self) -> QWidget:
        p = self.palette_
        page, column = self._page()
        top, self.home_subtitle = self._header(column, t("Your phone"))
        self.undo_button = button(t("Undo"), self.undo)
        decorate(self.undo_button, "undo", p.ink)
        self.examine_button = button(t("Examine phone"), self.examine, main=True)
        decorate(self.examine_button, "scan", p.on_accent)
        top.addWidget(self.undo_button)
        top.addWidget(self.examine_button)
        area, self.home_column = self._scroll()
        column.addWidget(area, 1)
        return page

    def _optimize(self) -> QWidget:
        page, column = self._page()
        top, self.hint = self._header(column, t("Optimize"))
        self.tabs = Segmented([t(name) for name in TABS])
        self.tabs.changed.connect(self._open_tab)
        top.addWidget(self.tabs, 0, Qt.AlignmentFlag.AlignBottom)
        box = frame("card")
        inside = QVBoxLayout(box)
        inside.setContentsMargins(0, 6, 0, 0)
        inside.setSpacing(0)
        area, self.list = self._scroll()
        self.list.setSpacing(0)
        inside.addWidget(area, 1)
        bar = frame("bar")
        bar.setStyleSheet("QFrame[kind=\"bar\"] { border-bottom-left-radius: 16px; border-bottom-right-radius: 16px; }")
        row = QHBoxLayout(bar)
        row.setContentsMargins(18, 12, 14, 12)
        row.setSpacing(12)
        row.addWidget(label(t("Profile"), "small"))
        self.profile = Segmented([t(name) for name in PROFILE_NAMES.values()])
        self.profile.changed.connect(lambda _: self.replan())
        row.addWidget(self.profile)
        self.measuring = Switch(self.palette_, t("Measure"))
        row.addWidget(self.measuring)
        row.addStretch()
        self.apply_button = button(t("Apply"), self.apply, main=True)
        row.addWidget(self.apply_button)
        inside.addWidget(bar)
        column.addWidget(box, 1)
        return page

    def _live(self) -> QWidget:
        p = self.palette_
        page, column = self._page()
        top, self.live_phone = self._header(column, t("Live monitor"))
        self.live_status = label("", "pill")
        top.addWidget(self.live_status, 0, Qt.AlignmentFlag.AlignVCenter)
        self.monitor_button = button(t("Pause"), self.toggle_monitor)
        decorate(self.monitor_button, "pause", p.ink)
        top.addWidget(self.monitor_button)
        self.live_note = label("", "small", wrap=True)
        column.addWidget(self.live_note)
        holder = QWidget()
        self.grid = QGridLayout(holder)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(14)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(holder)
        column.addWidget(area, 1)
        return page

    def _working(self) -> QWidget:
        page, column = self._page()
        column.addStretch(1)
        self.ring = Ring(self.palette_)
        column.addWidget(self.ring, 0, Qt.AlignmentFlag.AlignHCenter)
        self.title = label("", "title", wrap=True)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(self.title)
        self.detail = label("", "soft", wrap=True)
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(self.detail)
        self.again = button("", self._again, main=True)
        self.again.hide()
        column.addWidget(self.again, 0, Qt.AlignmentFlag.AlignHCenter)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        self.log.hide()
        column.addWidget(self.log, 3)
        column.addStretch(1)
        return page

    # --- Navegación --------------------------------------------------------

    def _navigate(self, page: int) -> None:
        if page == LIVE:
            self.start_monitor()
            return
        self.stop_monitor(restore=False)
        self._open(page)

    def _open(self, page: int) -> None:
        self.pages.setCurrentIndex(page)
        if page == WORK:  # ninguna sección marcada mientras trabaja o muestra un resultado
            self.nav.setExclusive(False)
            for item in self.nav_buttons:
                item.setChecked(False)
            self.nav.setExclusive(True)
        else:
            self.nav.button(page).setChecked(True)
        self._refresh()

    def _again(self) -> None:
        if self.again.property("action") == "undo":
            self.undo()
        else:
            self.examine()

    # --- Trabajo en segundo plano ------------------------------------------

    def _post(self, function: Callable[..., None], *args: Any) -> None:
        try:
            self.bridge.call.emit(lambda: function(*args))
        except RuntimeError:
            pass  # la ventana ya se cerró: el hilo del monitor termina solo, sin nadie a quien avisar

    def _work(self, title: str, job: Callable[[Progress], Any], done: Callable[[Any], None]) -> None:
        self.stop_monitor(restore=False)
        self.busy = True
        self._open(WORK)
        self.ring.show_value(0, "0 %")
        self.title.setText(title)
        self.detail.setText("")
        self.again.hide()
        self.log.hide()
        self.log.clear()
        self._refresh()
        self._hold_gc()

        def run() -> None:
            try:
                result = job(lambda fraction, text: self._post(self._advance, fraction, text))
            except AdbError as exc:
                self._post(self._failed, str(exc))
            except Exception as exc:  # un fallo inesperado no debe dejar la ventana bloqueada
                self._post(self._failed, t("Unexpected error: {error}", error=f"{type(exc).__name__}: {exc}"))
            else:
                self._post(self._finished, done, result)

        threading.Thread(target=run, daemon=True).start()

    def _advance(self, fraction: float, text: str) -> None:
        self.ring.show_value(fraction, f"{round(fraction * 100)} %")
        self.detail.setText(text)

    def _hold_gc(self) -> None:
        """Python limpia memoria en cualquier hilo. Si uno de trabajo borrara controles
        viejos, Qt los destruiría fuera de su hilo: se limpia aquí y se pausa mientras haya hilos."""
        if not self.gc_holds:
            gc.collect()
            gc.disable()
        self.gc_holds += 1

    def _release_gc(self) -> None:
        self.gc_holds -= 1
        if not self.gc_holds:
            gc.enable()

    def _finished(self, done: Callable[[Any], None], result: Any) -> None:
        self._release_gc()
        self.busy = self.changing = False
        done(result)
        self._refresh()

    def _failed(self, message: str) -> None:
        self._release_gc()
        if self.changing:
            message += "\n\n" + t("If any change was applied, you can revert it with 'Undo'.")
            # Esa propuesta ya no vale: aplicarla otra vez no haría nada y diría que sí.
            self.actions = [[], [], []]
            self._show_list()
        self.busy = self.changing = False
        self._conclude(BAD, t("Could not finish"), message, t("Examine again"))
        self._refresh()

    def _conclude(self, level: str, title: str, detail: str, text: str, action: str = "examine") -> None:
        """Pantalla final. Debe verse de lejos que ya terminó."""
        self._open(WORK)
        symbol = {GOOD: "✓", WARN: "!", BAD: "✕"}[level]
        color = {GOOD: self.palette_.good, WARN: self.palette_.warn, BAD: self.palette_.bad}[level]
        self.ring.show_value(1, symbol, color)
        self.title.setText(title)
        self.detail.setText(detail)
        self.again.setText(text)
        self.again.setProperty("action", action)
        self.again.show()

    # --- Acciones ----------------------------------------------------------

    @property
    def _profile(self) -> str:
        return list(PROFILE_NAMES)[max(self.profile.index, 0)]

    def examine(self) -> None:
        if self.busy:
            return
        profile = self._profile

        def job(progress: Progress) -> tuple[Adb, Facts, list[list[Action]]]:
            progress(0.02, t("Looking for the phone"))
            adb = self.connector()
            # La ventana no muestra qué procesos usan más memoria: no vale la pena esperar a medirlo.
            facts = collect(adb, progress=progress, processes=False)
            progress(0.9, t("Preparing the suggestions"))
            return adb, facts, self._plan(adb, facts, profile)

        def done(result: tuple[Adb, Facts, list[list[Action]]]) -> None:
            self.adb, self.facts, self.actions = result
            self._show_phone()
            self._show_home()
            self._show_list()
            self._open(HOME)

        self._work(t("Examining the phone"), job, done)

    @staticmethod
    def _plan(adb: Adb, facts: Facts, profile: str) -> list[list[Action]]:
        return [*app_actions(facts, profile), tuning_actions(adb, facts, profile)]

    def replan(self, keep_selection: bool = False, page: int = OPTIMIZE) -> None:
        if self.busy or self.adb is None or self.facts is None or not any(self.actions):
            return
        adb, facts, profile = self.adb, self.facts, self._profile
        marked = {a.apply: a.selected for group in self.actions for a in group} if keep_selection else {}

        def job(progress: Progress) -> list[list[Action]]:
            progress(0.3, t(PROFILES[profile]))
            return self._plan(adb, facts, profile)

        def done(result: list[list[Action]]) -> None:
            for action in (a for group in result for a in group):
                action.selected = marked.get(action.apply, action.selected)
            self.actions = result
            self._show_list()
            self._show_home()
            self._open(page)

        self._work(t("Preparing the suggestions"), job, done)

    @property
    def chosen(self) -> list[Action]:
        return [a for group in self.actions for a in group if a.selected]

    def apply(self) -> None:
        if self.busy or not self.chosen or self.facts is None:
            return
        chosen = self.chosen
        self._ask(
            t("Apply {changes}?", changes=count_text(len(chosen))),
            t(
                "On {phone}. You can undo them, except for clearing caches.",
                phone=f"{self.facts.brand} {self.facts.model}",
            ),
            [a.summary for a in chosen], t("Apply"), lambda: self._apply(chosen),
        )

    def _apply(self, chosen: list[Action]) -> None:
        adb, facts, measuring = self.adb, self.facts, self.measuring.isChecked()
        if adb is None or facts is None:
            return
        self.changing = True
        # Medir tarda mucho más que aplicar, así que se lleva casi toda la barra.
        start, end = (0.45, 0.55) if measuring else (0.0, 1.0)
        warning = t("Don't touch the phone: I will open and close some apps.")

        def job(progress: Progress) -> tuple[int, list]:
            before = None
            if measuring:
                before = measure(
                    adb, facts.enabled, progress=lambda f: progress(f * start, f"{t('Measuring before.')} {warning}")
                )
            session = Session.create(adb.serial or "", facts.model, chosen)
            session.apply(adb, self._report, self._steps(progress, len(chosen), start, end))
            rows = []
            if before:
                removed = {a.package for a in chosen if a.kind == "disable"}
                after = measure(
                    adb, facts.enabled - removed,
                    progress=lambda f: progress(end + f * (1 - end), f"{t('Measuring after.')} {warning}"),
                )
                rows = compare(before, after)
            return sum(a.status != DONE for a in chosen), rows  # también los que no respondieron a tiempo

        def done(result: tuple[int, list]) -> None:
            failed, rows = result
            if rows:
                self._write("\n" + t("Before and after"))
            for row in rows:
                tag = {"better": GOOD, "worse": BAD}.get(row.verdict, "")
                self._write(f"{row.name}: {row.before} → {row.after} ({t(VERDICT_NAMES[row.verdict])})", tag)
            self.actions = [[], [], []]
            self._show_list()
            self._show_home()
            text = t("You can unplug the phone now. Restart it so it starts clean.")
            if any(row.verdict == "worse" for row in rows):
                text += " " + t("Something got worse: you can go back with 'Undo'.")
            if failed:
                title = t("Finished, but {failed} of {total} failed", failed=failed, total=len(chosen))
                self._conclude(WARN, title, text, t("Examine again"))
            else:
                count = len(chosen)
                title = t("Done, 1 change applied") if count == 1 else t("Done, {count} changes applied", count=count)
                self._conclude(GOOD, title, text, t("Examine again"))

        self._work(t("Applying changes"), job, done)
        self.log.show()

    def _steps(self, progress: Progress, total: int, start: float, end: float) -> Callable[[Action], None]:
        """Avisa antes de cada cambio, para que se vea cuál está en marcha."""
        number = 0

        def starting(action: Action) -> None:
            nonlocal number
            progress(
                start + (end - start) * number / total,
                t("{number} of {total}", number=number + 1, total=total) + f"  ·  {action.title}",
            )
            number += 1

        return starting

    def _report(self, action: Action, error: str) -> None:
        if error:
            self._post(self._write, f"✕  {action.title}: {error}", BAD)
        else:
            self._post(self._write, f"✓  {action.title}", GOOD)

    def undo(self) -> None:
        if self.busy:
            return

        def job(progress: Progress) -> tuple[Adb, Session | None]:
            progress(0.3, t("Looking for this phone's last session"))
            adb = self.connector()
            return adb, Session.latest(adb.serial or "")

        def done(result: tuple[Adb, Session | None]) -> None:
            adb, session = result
            if session is None:
                self._conclude(
                    GOOD, t("Nothing to undo"), t("This phone has no changes left to revert."),
                    t("Examine phone"),
                )
                return
            self._open(HOME)
            self._ask(
                t("Undo {changes}?", changes=count_text(len(session.undoable))),
                t("The phone will go back to how it was."),
                [a.summary for a in session.undoable], t("Undo"), lambda: self._undo(adb, session),
            )

        self._work(t("One moment"), job, done)

    def _undo(self, adb: Adb, session: Session) -> None:
        self.changing = True
        total = len(session.undoable)

        def done(_: None) -> None:
            self.actions = [[], [], []]
            self._show_list()
            self._show_home()
            left = len(session.undoable)
            if left:
                self._conclude(
                    WARN, t("Could not undo {changes}", changes=count_text(left)),
                    t("You can try again."), t("Undo"), "undo",
                )
            else:
                self._conclude(
                    GOOD, t("Done, everything undone"), t("The phone is back to how it was."), t("Examine again")
                )

        self._work(
            t("Undoing changes"),
            lambda progress: session.undo(adb, self._report, self._steps(progress, total, 0.0, 1.0)),
            done,
        )
        self.log.show()

    # --- Monitor en vivo ---------------------------------------------------

    def toggle_monitor(self) -> None:
        if self.watching:
            self.stop_monitor(restore=False)
            self.live_status.setText(t("Paused"))
            self.live_status.setProperty("kind", "pill-warning")
            self._polish(self.live_status)
        elif not self.busy:
            self.start_monitor()

    def start_monitor(self, interval: float = DEFAULT_INTERVAL) -> None:
        if self.busy or self.watching:
            return
        stop = self.watching = threading.Event()
        self.watch_id += 1
        ident, adb = self.watch_id, self.adb
        self.readings = 0
        self.interval = interval
        if self.pages.currentIndex() != LIVE:
            self._clear_tiles()
        self._open(LIVE)
        self._status(t("Looking for the phone"), "pill-warning")
        self._hold_gc()

        def run() -> None:
            try:
                phone = adb or self.connector()
                self._post(self._monitor_phone, ident, phone_name(phone))
                monitor = Monitor(phone)
                while not stop.is_set():
                    try:
                        reading = monitor.read()
                    except (DeviceLost, NoAnswer):
                        monitor.reset()
                        self._post(self._monitor_lost, ident)
                    else:
                        self._post(self._monitor_show, ident, reading)
                    stop.wait(interval)
            except AdbError as exc:
                self._post(self._monitor_failed, ident, str(exc))
            except Exception as exc:  # un fallo inesperado no debe dejar el monitor colgado
                error = t("Unexpected error: {error}", error=f"{type(exc).__name__}: {exc}")
                self._post(self._monitor_failed, ident, error)
            finally:
                self._post(self._release_gc)

        threading.Thread(target=run, daemon=True).start()

    def stop_monitor(self, restore: bool = True) -> None:
        if not self.watching:
            return
        self.watching.set()  # el hilo termina en su próxima vuelta
        self.watching = None
        self.watch_id += 1
        if restore:
            self._open(HOME)
        self._refresh()

    def _status(self, text: str, kind: str) -> None:
        self.live_status.setText(text)
        self.live_status.setProperty("kind", kind)
        self._polish(self.live_status)

    def _monitor_phone(self, ident: int, name: str) -> None:
        if ident == self.watch_id and name:
            self.live_phone.setText(name)
            if self.facts is None:
                self.phone.setText(name)
                self.connection.setText("●  " + t("Connected by USB"))
                self.connection.setProperty("kind", "good")
                self._polish(self.connection)
                self.connection.show()

    def _monitor_show(self, ident: int, reading: Reading) -> None:
        if ident != self.watch_id:
            return
        self.readings += 1
        if self.readings % COLLECT_EVERY == 0:
            gc.collect()  # aquí, en el hilo de la ventana, es seguro
        rows = gauges(reading)
        if [row.key for row in rows] != list(self.tiles):
            self._build_tiles(rows)
        for row in rows:
            value = chart_value(row.key, reading)
            if value is not None:
                self.history.setdefault(row.key, deque(maxlen=HISTORY)).append(value)
            self._update_tile(self.tiles[row.key], row)
        self._status(t("Live · every {seconds} s", seconds=f"{self.interval:g}"), "pill")
        self.live_note.setText(t("It only reads: it changes nothing."))

    def _monitor_lost(self, ident: int) -> None:
        if ident == self.watch_id:
            self._status(t("The phone disconnected. Waiting for it to come back..."), "pill-warning")

    def _monitor_failed(self, ident: int, message: str) -> None:
        if ident != self.watch_id:
            return
        self.stop_monitor(restore=False)
        self._conclude(BAD, t("Could not start the monitor"), message, t("Examine phone"))

    def _clear_tiles(self) -> None:
        clear(self.grid)
        self.tiles = {}
        self.history = {}

    def _build_tiles(self, rows: list[Gauge]) -> None:
        self._clear_tiles()
        for number, row in enumerate(rows):
            card = frame("card")
            card.setMinimumHeight(150)
            inside = QVBoxLayout(card)
            inside.setContentsMargins(16, 14, 16, 12)
            inside.setSpacing(2)
            inside.addWidget(label(row.label, "small"))
            value = label("", "big")
            inside.addWidget(value)
            detail = label("", "small", wrap=True)
            inside.addWidget(detail)
            inside.addStretch()
            tile: dict[str, Any] = {"card": card, "value": value, "detail": detail, "chart": None}
            if row.key in CHART_KEYS:
                tile["chart"] = Sparkline(self.palette_.accent)
                inside.addWidget(tile["chart"])
            self.tiles[row.key] = tile
            self.grid.addWidget(card, number // 3, number % 3)
        for column in range(3):
            self.grid.setColumnStretch(column, 1)
        self.grid.setRowStretch(len(rows) // 3 + 1, 1)

    def _update_tile(self, tile: dict[str, Any], row: Gauge) -> None:
        p = self.palette_
        color = p.bad if row.alert else getattr(p, CHART_COLORS.get(row.key, "accent"))
        tile["value"].setText(row.value)
        tile["value"].setStyleSheet(f"color: {p.bad};" if row.alert else "")
        tile["detail"].setText(row.detail or " ")
        if tile["chart"] is not None:
            tile["chart"].set_values(list(self.history.get(row.key, [])), color)

    # --- Presentación ------------------------------------------------------

    def _polish(self, widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def _show_phone(self) -> None:
        if self.facts:
            self.phone.setText(f"{self.facts.brand} {self.facts.model}")
            self.phone_detail.setText(f"Android {self.facts.android}")
            self.connection.setText("●  " + t("Connected by USB"))
            self.connection.setProperty("kind", "good")
            self._polish(self.connection)
            self.connection.show()
            self.phone_detail.show()

    def _show_home(self) -> None:
        """Inicio: una bienvenida o el resumen del teléfono."""
        clear(self.home_column)
        self.examine_button.setVisible(self.facts is not None)  # sin examinar, el botón está en la bienvenida
        if self.facts is None:
            self.home_subtitle.setText(t("Examining only reads: it changes nothing."))
            self.home_column.addWidget(self._welcome())
            self.home_column.addStretch()
            return
        facts = self.facts
        self._show_phone()
        self.home_subtitle.setText(
            f"{facts.brand} {facts.model}  ·  Android {facts.android}  ·  "
            + t("Everything you change can be undone.")
        )
        stats = QGridLayout()
        stats.setSpacing(12)
        for number, stat in enumerate(stat_cards(facts)):
            stats.addWidget(self._stat(*stat), number // 2, number % 2)
        self.home_column.addLayout(stats)
        if any(self.actions):
            self.home_column.addWidget(self._call_to_action())
        self.home_column.addWidget(self._findings(diagnose(facts), recommend(facts)))
        self.home_column.addStretch()

    def _welcome(self) -> QWidget:
        p = self.palette_
        hero = frame("hero")
        row = QHBoxLayout(hero)
        row.setContentsMargins(28, 28, 28, 28)
        row.setSpacing(24)
        badge = QLabel()
        badge.setFixedSize(88, 88)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(f"background: {p.card}; border: 1px solid {p.line}; border-radius: 24px;")
        badge.setPixmap(pixmap("usb", p.accent, 40, 1.8))
        row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(8)
        texts.addWidget(label(t("Connect the phone by USB"), "big"))
        texts.addWidget(label(t("Unlock it, turn on USB debugging, and click Examine phone."), "soft", wrap=True))
        start = button(t("Examine phone"), self.examine, main=True)
        decorate(start, "scan", p.on_accent)
        texts.addSpacing(8)
        texts.addWidget(start, 0, Qt.AlignmentFlag.AlignLeft)
        row.addLayout(texts, 1)
        return hero

    def _stat(self, name: str, value: str, caption: str, level: str, fraction: float | None) -> QWidget:
        p = self.palette_
        card = frame("card")
        inside = QVBoxLayout(card)
        inside.setContentsMargins(18, 14, 18, 16)
        inside.setSpacing(6)
        top = QHBoxLayout()
        top.addWidget(label(name, "small"))
        top.addStretch()
        top.addWidget(label(t(LEVEL_NAMES[level]), level))
        inside.addLayout(top)
        inside.addWidget(label(value, "big"))
        inside.addWidget(label(caption, "small", wrap=True))
        if fraction is not None:
            meter = Meter(p)
            meter.set_value(fraction, {GOOD: p.accent, WARN: p.warn, BAD: p.bad}[level])
            inside.addWidget(meter)
        return card

    def _call_to_action(self) -> QWidget:
        p = self.palette_
        box = frame("hero")
        row = QHBoxLayout(box)
        row.setContentsMargins(22, 16, 16, 16)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        total = sum(len(group) for group in self.actions)
        texts.addWidget(label(t("I found {count} possible changes", count=total), "heading"))
        texts.addWidget(label(t("Select what you want to change. You confirm at the end."), "small", wrap=True))
        row.addLayout(texts, 1)
        review = button(t("Review {changes}", changes=count_text(len(self.chosen))), lambda: self._open(OPTIMIZE),
                        main=True)
        decorate(review, "optimize", p.on_accent)
        row.addWidget(review)
        return box

    def _findings(self, findings: list[Finding], advice: list[Advice]) -> QWidget:
        box = frame("card")
        column = QVBoxLayout(box)
        column.setContentsMargins(20, 16, 20, 18)
        column.setSpacing(10)
        column.addWidget(label(t("Diagnosis"), "heading"))
        for finding in findings:
            column.addWidget(self._line(finding.title, finding.detail, finding.level))
        if advice:
            column.addSpacing(8)
            column.addWidget(label(t("Recommendations"), "heading"))
            for item in advice:
                column.addWidget(self._line(item.title, item.detail, ""))
            column.addWidget(label(disclaimer(), "small", wrap=True))
        return box

    def _line(self, title: str, detail: str, level: str) -> QWidget:
        p = self.palette_
        item = QWidget()
        row = QHBoxLayout(item)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(12)
        dot = QLabel()
        dot.setFixedSize(10, 10)
        color = {GOOD: p.good, WARN: p.warn, BAD: p.bad}.get(level, p.blue)
        dot.setStyleSheet(f"background: {color}; border-radius: 5px;")
        row.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(label(title, "strong", wrap=True))
        if detail:
            texts.addWidget(label(detail, "small", wrap=True))
        row.addLayout(texts, 1)
        return item

    def _open_tab(self, index: int) -> None:
        self.tab = index
        self._show_list()
        self._refresh()

    def _show_list(self) -> None:
        clear(self.list)
        self.tabs.set_index(self.tab)
        if self.facts is None:
            self.hint.setText(t("Examine the phone to see what can be changed."))
        else:
            self.hint.setText(t("Select what you want to change. You confirm at the end."))
        actions = self.actions[self.tab]
        if not actions:
            empty = label(t("There is nothing to suggest here."), "soft")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setMinimumHeight(160)
            self.list.addWidget(empty)
        for action in actions:
            self.list.addWidget(self._row(action))
        self.list.addStretch()

    def _row(self, action: Action) -> QWidget:
        row = frame("row")
        line = QHBoxLayout(row)
        line.setContentsMargins(18, 12, 18, 12)
        line.setSpacing(14)
        check = Check(self.palette_, action.selected)
        line.addWidget(check, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(label(action.title, "strong", wrap=True))
        texts.addWidget(label(t("Effect: {effect}", effect=action.impact), "small", wrap=True))
        if action.note:
            texts.addWidget(label(t("Use: {use}", use=action.note), "small", wrap=True))
        line.addLayout(texts, 1)

        def toggle(on: bool) -> None:
            action.selected = on
            self._refresh()

        check.toggled.connect(toggle)
        row.mousePressEvent = lambda _: check.toggle()  # toda la fila marca la casilla
        row.setCursor(Qt.CursorShape.PointingHandCursor)
        return row

    def _refresh(self) -> None:
        count = len(self.chosen)
        free = not self.busy
        for control in (self.examine_button, self.undo_button, self.profile, self.language, self.theme,
                        self.monitor_button, *self.nav_buttons):
            control.setEnabled(free)
        self.monitor_button.setText(t("Pause") if self.watching else t("Resume"))
        p = self.palette_
        decorate(self.monitor_button, "pause" if self.watching else "play", p.ink)
        self.apply_button.setEnabled(bool(count) and free)
        self.apply_button.setText(t("Apply {changes}", changes=count_text(count)) if count else t("Apply"))
        names = [f"{t(name)}  {sum(a.selected for a in group)}/{len(group)}"
                 for name, group in zip(TABS, self.actions, strict=True)]
        self.tabs.set_items(names)
        self.tabs.set_index(self.tab)
        total = sum(len(group) for group in self.actions)
        self.nav_buttons[OPTIMIZE].setText("  " + t("Optimize") + (f"   {count}" if total else ""))

    def _ask(self, title: str, detail: str, lines: list[str], text: str, accept: Callable[[], None]) -> None:
        """Hoja de confirmación dentro de la propia ventana."""
        self._dismiss()
        shade = QWidget(self)
        shade.setObjectName("shade")
        shade.setStyleSheet(stylesheet(self.palette_))
        shade.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        shade.setGeometry(self.rect())
        outer = QVBoxLayout(shade)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card = frame("sheet")
        card.setFixedWidth(500)
        card.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Maximum)
        column = QVBoxLayout(card)
        column.setContentsMargins(30, 28, 30, 24)
        column.setSpacing(8)
        heading = label(title, "title", wrap=True)
        column.addWidget(heading)
        column.addWidget(label(detail, "soft", wrap=True))
        if lines:
            area, inside = self._scroll()
            area.setFixedHeight(min(28 * len(lines) + 16, 280))
            inside.setSpacing(6)
            for line in lines:
                inside.addWidget(label(f"•  {line}", "", wrap=True))
            inside.addStretch()
            column.addSpacing(8)
            column.addWidget(area)
        buttons = QHBoxLayout()
        buttons.addStretch()

        def accepted() -> None:
            self._dismiss()
            accept()

        buttons.addWidget(button(t("Cancel"), self._dismiss))
        self.accept_button = button(text, accepted, main=True)
        buttons.addWidget(self.accept_button)
        column.addSpacing(14)
        column.addLayout(buttons)
        outer.addWidget(card)
        shade.show()
        shade.raise_()
        self.sheet = shade

    def _dismiss(self) -> None:
        if self.sheet is not None:
            discard(self.sheet)
            self.sheet = None

    def resizeEvent(self, event: Any) -> None:
        if self.sheet is not None:
            self.sheet.setGeometry(self.rect())
        super().resizeEvent(event)

    def _write(self, text: str, tag: str = "") -> None:
        p = self.palette_
        color = {GOOD: p.good, BAD: p.bad, WARN: p.warn}.get(tag, p.ink)
        self.log.append(f'<span style="color:{color}">{escape(text)}</span>')

    def closeEvent(self, event: QCloseEvent) -> None:
        self.stop_monitor(restore=False)
        if self.changing and not self.closing:
            event.ignore()

            def close() -> None:
                self.closing = True
                self.close()

            self._ask(t("Close anyway?"), t("The phone has unfinished changes."), [], t("Close"), close)
        else:
            event.accept()


# --- Datos que muestra la ventana ---------------------------------------------

CHART_KEYS = {"battery", "temperature", "cpu", "ram", "storage", "network"}
CHART_COLORS = {"cpu": "accent", "ram": "purple", "temperature": "warn", "battery": "blue", "storage": "blue",
                "network": "purple"}


def chart_value(key: str, reading: Reading) -> float | None:
    """El número que dibuja la gráfica de cada dato del monitor."""
    if key == "battery":
        return reading.battery_level
    if key == "temperature":
        return reading.battery_temp
    if key == "cpu":
        return reading.cpu_percent
    if key == "ram" and reading.ram_total and reading.ram_used is not None:
        return reading.ram_used / reading.ram_total
    if key == "storage" and reading.storage_used is not None and reading.storage_free is not None:
        return reading.storage_used
    if key == "network":
        return reading.download
    return None


def stat_cards(facts: Facts) -> list[tuple[str, str, str, str, float | None]]:
    """Tarjetas del inicio: nombre, valor, detalle, nivel y barra (de 0 a 1)."""
    cards: list[tuple[str, str, str, str, float | None]] = []
    percent = facts.storage_percent
    if percent is not None and facts.storage_free is not None:
        level = BAD if percent >= 85 else WARN if percent >= 70 else GOOD
        cards.append((t("Storage used"), f"{percent}%", t("{free} free", free=gigabytes(facts.storage_free)), level,
                      percent / 100))
    if facts.ram_total:
        caption = t("{size} available now.", size=gigabytes(facts.ram_available)) if facts.ram_available else ""
        used = 1 - facts.ram_available / facts.ram_total if facts.ram_available else None
        cards.append((t("Memory"), gigabytes(facts.ram_total), caption, WARN if facts.ram_total <= LOW_RAM else GOOD,
                      used))
    if facts.battery_cycles or facts.battery_level is not None:
        hot = facts.battery_temp is not None and facts.battery_temp >= 42
        worn = bool(facts.battery_cycles and facts.battery_cycles >= HIGH_CYCLES)
        value = t("{cycles} cycles", cycles=facts.battery_cycles) if facts.battery_cycles else f"{facts.battery_level}%"
        caption = f"{decimal(facts.battery_temp)} °C" if facts.battery_temp is not None else ""
        if facts.battery_cycles and facts.battery_level is not None:
            caption = " · ".join(filter(None, (f"{facts.battery_level}%", caption)))
        level = BAD if hot else WARN if worn else GOOD
        fraction = facts.battery_level / 100 if facts.battery_level is not None else None
        cards.append((t("Battery"), value, caption, level, fraction))
    if facts.android:
        age = patch_age(facts)
        caption = t("Security patch: {date}", date=facts.patch) if facts.patch else ""
        cards.append((t("Security"), f"Android {facts.android}", caption, WARN if age else GOOD, None))
    return cards


def escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")


def main() -> int:
    if not i18n.started():
        i18n.start()
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setApplicationName("Android Doctor")
    window = Window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
