"""Interfaz gráfica. Usa el mismo motor que los comandos de terminal.

El teléfono se consulta en un hilo aparte para no congelar la ventana. Ese
hilo nunca toca los controles: deja mensajes en una cola que la ventana lee.
"""

from __future__ import annotations

import gc
import queue
import threading
from collections.abc import Callable
from tkinter import font as tkfont
from typing import Any

import customtkinter as ctk

from . import i18n, settings
from .adb import Adb, AdbError, DeviceLost, NoAnswer, find_adb
from .advice import Advice, disclaimer, recommend
from .diagnosis import BAD, GOOD, LEVEL_NAMES, WARN, Finding, diagnose
from .facts import Facts, collect
from .i18n import N_, t
from .measure import VERDICT_NAMES, compare, measure
from .monitor import DEFAULT_INTERVAL, Gauge, Monitor, gauges, phone_name
from .plan import PROFILE_NAMES, PROFILES, Action, app_actions, tuning_actions
from .session import DONE, Session

# Cada color es (claro, oscuro).
BG = ("#f2f2f7", "#101012")
CARD = ("#ffffff", "#1c1c1e")
FIELD = ("#e6e6eb", "#2c2c2e")
HOVER = ("#d9d9df", "#3a3a3c")
INK = ("#1d1d1f", "#f5f5f7")
SOFT = ("#63636a", "#a1a1a6")
LINE = ("#e6e6eb", "#2c2c2e")
ACCENT = ("#0b6b57", "#15806a")
ACCENT_HOVER = ("#095546", "#1a937a")
OFF = ("#b9c7c2", "#2f3a37")
OFF_TEXT = ("#ffffff", "#7d8a86")
LEVEL_COLORS = {GOOD: ("#1f7a4d", "#4cc38a"), WARN: ("#9a5700", "#f0a848"), BAD: ("#b3261e", "#ff7a70")}

THEMES = {"system": N_("Auto"), "light": N_("Light"), "dark": N_("Dark")}
TABS = (N_("Preinstalled"), N_("Your apps"), N_("Settings"))
ROWS_PER_TICK = 4  # dibujar 80 apps de golpe congelaría la ventana
COLLECT_EVERY = 15  # lecturas del monitor entre limpiezas de memoria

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


class Window:
    def __init__(self, root: ctk.CTk, connector: Callable[[], Adb] = connect):
        self.root = root
        self.connector = connector
        self.messages: queue.Queue[Callable[[], None]] = queue.Queue()
        self.busy = False
        self.changing = False  # hay cambios a medias en el teléfono
        self.adb: Adb | None = None
        self.facts: Facts | None = None
        self.actions: list[list[Action]] = [[], [], []]
        self.tab = 0
        self.drawing = 0  # identifica el dibujo vigente de la lista
        self.sheet: ctk.CTkFrame | None = None
        self.width = 0
        self.row_labels: list[ctk.CTkLabel] = []
        self.gc_holds = 0  # hilos vivos que no deben limpiar memoria
        self.watching: threading.Event | None = None  # monitor en marcha
        self.watch_id = 0  # descarta lecturas de un monitor ya detenido
        self.readings = 0
        self.tiles: dict[str, dict[str, Any]] = {}
        self.columns = 0
        families = set(tkfont.families(root))
        preferred = ("SF Pro Text", "Segoe UI Variable Text", "Segoe UI", "Inter", "Noto Sans", "DejaVu Sans")
        self.family = next((name for name in preferred if name in families), "TkDefaultFont")
        self._build()
        self._show_findings([])
        self._show_welcome()
        self._refresh()
        self._poll()

    # --- Piezas ------------------------------------------------------------

    def _font(self, size: int = 13, bold: bool = False) -> ctk.CTkFont:
        return ctk.CTkFont(self.family, size, "bold" if bold else "normal")

    def _label(self, parent: Any, text: str, size: int = 13, bold: bool = False, color: Any = INK, **options: Any):
        options.setdefault("justify", "left")
        return ctk.CTkLabel(parent, text=text, font=self._font(size, bold), text_color=color, **options)

    def _button(self, parent: Any, text: str, command: Callable[[], None], main: bool = False) -> ctk.CTkButton:
        return ctk.CTkButton(
            parent, text=text, command=command, height=38, corner_radius=19, font=self._font(13, main),
            fg_color=ACCENT if main else FIELD, hover_color=ACCENT_HOVER if main else HOVER,
            text_color="#ffffff" if main else INK, text_color_disabled=OFF_TEXT if main else SOFT,
        )

    def _choice(self, parent: Any, values: list[str], command: Callable[[str], None]) -> ctk.CTkSegmentedButton:
        return ctk.CTkSegmentedButton(
            parent, values=values, command=command, height=32, corner_radius=10, border_width=4, font=self._font(12),
            fg_color=FIELD, unselected_color=FIELD, unselected_hover_color=HOVER,
            selected_color=("#ffffff", "#55555a"), selected_hover_color=("#ffffff", "#55555a"),
            text_color=INK, text_color_disabled=SOFT,
        )

    # --- Construcción -----------------------------------------------------

    def _build(self) -> None:
        self.root.title("Android Doctor")
        self.root.configure(fg_color=BG)
        self.root.geometry("1080x720")
        self.root.minsize(720, 560)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

        top = ctk.CTkFrame(self.root, fg_color="transparent")
        top.pack(fill="x", padx=24, pady=(18, 14))
        names = ctk.CTkFrame(top, fg_color="transparent")
        names.pack(side="left")
        self._label(names, "Android Doctor", 24, True).pack(anchor="w")
        self.phone = self._label(names, t("No phone examined yet"), color=SOFT)
        self.phone.pack(anchor="w")
        self.examine_button = self._button(top, t("Examine phone"), self.examine, main=True)
        self.examine_button.pack(side="right")
        themes = [t(name) for name in THEMES.values()]
        self.theme = self._choice(top, themes, lambda name: self._change_theme(list(THEMES)[themes.index(name)]))
        self.theme.set(t(THEMES[load_theme()]))
        self.theme.pack(side="right", padx=12)
        languages = i18n.available()
        self.language = ctk.CTkOptionMenu(
            top, values=list(languages.values()), width=96, height=32, corner_radius=10, font=self._font(12),
            dropdown_font=self._font(12), fg_color=FIELD, button_color=FIELD, button_hover_color=HOVER, text_color=INK,
            dropdown_fg_color=CARD, dropdown_hover_color=FIELD, dropdown_text_color=INK, text_color_disabled=SOFT,
            command=lambda name: self._change_language(next(c for c, n in languages.items() if n == name)),
        )
        self.language.set(languages[i18n.language()])
        self.language.pack(side="right")

        # Abajo primero, para que nunca lo tape la zona central.
        bottom = ctk.CTkFrame(self.root, fg_color=CARD, corner_radius=20)
        bottom.pack(side="bottom", fill="x", padx=24, pady=(14, 20))
        self._label(bottom, t("Profile"), 12, color=SOFT).pack(side="left", padx=(18, 0))
        self.profile = self._choice(bottom, [t(name) for name in PROFILE_NAMES.values()], lambda _: self.replan())
        self.profile.set(t(PROFILE_NAMES["balanced"]))
        self.profile.pack(side="left", padx=(8, 0), pady=13)
        self.measuring = ctk.CTkSwitch(
            bottom, text=t("Measure"), font=self._font(12), text_color=INK, progress_color=ACCENT,
            fg_color=("#c7c7cc", "#48484a"), button_color=("#63636a", "#ffffff"), button_hover_color=SOFT,
        )
        self.measuring.pack(side="left", padx=14)
        self.apply_button = self._button(bottom, t("Apply"), self.apply, main=True)
        self.apply_button.pack(side="right", padx=(8, 13))
        self.undo_button = self._button(bottom, t("Undo"), self.undo)
        self.undo_button.configure(width=96)
        self.undo_button.pack(side="right")

        middle = ctk.CTkFrame(self.root, fg_color="transparent")
        middle.pack(fill="both", expand=True, padx=24)
        # Columna izquierda: el diagnóstico y, abajo, el monitor en vivo (arriba no cabe en media pantalla).
        left = ctk.CTkFrame(middle, fg_color=CARD, corner_radius=20)
        left.pack(side="left", fill="y", padx=(0, 14))
        self.monitor_button = self._button(left, t("Live monitor"), self.toggle_monitor)
        self.monitor_button.pack(side="bottom", fill="x", padx=14, pady=14)
        self.findings = ctk.CTkScrollableFrame(
            left, fg_color=CARD, corner_radius=0, width=224, scrollbar_button_color=CARD,
            scrollbar_button_hover_color=HOVER,
        )
        self.findings.pack(fill="both", expand=True, padx=8, pady=(10, 0))
        self.right = ctk.CTkFrame(middle, fg_color=CARD, corner_radius=20)
        self.right.pack(side="left", fill="both", expand=True)

        # La zona derecha muestra la propuesta o el progreso, nunca ambos.
        self.proposal = ctk.CTkFrame(self.right, fg_color="transparent")
        self.tabs = self._choice(
            self.proposal, [t(name) for name in TABS], lambda name: self._open_tab(self.tabs.cget("values").index(name))
        )
        self.tabs.pack(fill="x", padx=6, pady=(4, 6))
        self.hint = self._label(self.proposal, "", 12, color=SOFT)
        self.hint.pack(anchor="w", padx=12)
        self.list = ctk.CTkScrollableFrame(
            self.proposal, fg_color="transparent", scrollbar_button_color=FIELD, scrollbar_button_hover_color=HOVER,
        )
        self.list.pack(fill="both", expand=True, pady=(4, 0))

        self.panel = ctk.CTkFrame(self.right, fg_color="transparent")
        self.badge = ctk.CTkFrame(self.panel, width=104, height=104, corner_radius=52)
        self.badge.pack(pady=(24, 10))
        self.big = self._label(self.badge, "", 46, True)
        self.big.place(relx=0.5, rely=0.5, anchor="center")
        self.title = self._label(self.panel, "", 22, True, justify="center")
        self.title.pack()
        self.detail = self._label(self.panel, "", 13, color=SOFT, justify="center")
        self.detail.pack(pady=(4, 12), padx=24)
        self.progress = ctk.CTkProgressBar(
            self.panel, height=10, corner_radius=5, progress_color=ACCENT, fg_color=FIELD
        )
        self.again = self._button(self.panel, "", self.examine, main=True)
        self.log = ctk.CTkTextbox(
            self.panel, fg_color=BG, text_color=INK, corner_radius=14, font=self._font(13), wrap="word",
            state="disabled", scrollbar_button_color=FIELD, scrollbar_button_hover_color=HOVER,
        )

        # Monitor en vivo: cabecera y una cuadrícula de datos.
        self.live = ctk.CTkFrame(self.right, fg_color="transparent")
        header = ctk.CTkFrame(self.live, fg_color="transparent")
        header.pack(fill="x", padx=10, pady=(8, 4))
        self._label(header, t("Live monitor"), 20, True).pack(anchor="w")
        self.live_phone = self._label(header, "", 13, color=SOFT)
        self.live_phone.pack(anchor="w")
        self.live_status = self._label(header, "", 12, color=SOFT)
        self.live_status.pack(anchor="w", pady=(2, 0))
        self.grid = ctk.CTkScrollableFrame(
            self.live, fg_color="transparent", scrollbar_button_color=FIELD, scrollbar_button_hover_color=HOVER,
        )
        self.grid.pack(fill="both", expand=True)

        self.right.bind("<Configure>", self._fit)

    def _fit(self, _: Any) -> None:
        """Ajusta los textos al ancho disponible, también en media pantalla."""
        width = round(self.right.winfo_width() / self.root._get_window_scaling())
        if abs(width - self.width) < 8:
            return
        self.width = width
        self.title.configure(wraplength=max(width - 110, 200))
        self.detail.configure(wraplength=max(width - 110, 200))
        self.live_status.configure(wraplength=max(width - 40, 200))
        for label in self.row_labels:
            label.configure(wraplength=max(width - 100, 200))
        if self.tiles and self._columns() != self.columns:
            self._place_tiles()

    def _mark(self, text: str, size: int, color: Any, background: Any) -> None:
        self.badge.configure(fg_color=background)
        self.big.configure(text=text, font=self._font(size, True), text_color=color, fg_color=background)

    def _change_theme(self, name: str) -> None:
        ctk.set_appearance_mode(name)
        settings.save("theme", name)
        self._color_log()

    def _change_language(self, code: str) -> None:
        """Vuelve a dibujar la ventana en otro idioma sin perder lo marcado."""
        if self.busy or code == i18n.language():
            return
        self.stop_monitor()
        profile, measuring = self._profile, self.measuring.get()
        i18n.set_language(code)
        settings.save("language", code)
        self.drawing += 1  # detiene el dibujo de la lista anterior
        for child in self.root.winfo_children():
            child.destroy()
        self.sheet = None
        self.width = 0
        self.row_labels = []
        self._build()
        self.profile.set(t(PROFILE_NAMES[profile]))
        if measuring:
            self.measuring.select()
        self._show_findings(diagnose(self.facts) if self.facts else [], recommend(self.facts) if self.facts else [])
        self._show_phone()
        if any(self.actions):
            self.replan(keep_selection=True)
        else:
            self._show_welcome()
        self._refresh()

    def _show_phone(self) -> None:
        if self.facts:
            self.phone.configure(text=f"{self.facts.brand} {self.facts.model}  ·  Android {self.facts.android}")

    # --- Trabajo en segundo plano ------------------------------------------

    def _poll(self) -> None:
        while True:
            try:
                message = self.messages.get_nowait()
            except queue.Empty:
                break
            message()
        self.root.after(50, self._poll)

    def _post(self, function: Callable[..., None], *args: Any) -> None:
        self.messages.put(lambda: function(*args))

    def _work(self, title: str, job: Callable[[Progress], Any], done: Callable[[Any], None]) -> None:
        self.stop_monitor(restore=False)
        self.busy = True
        self._show_panel()
        self._mark("0 %", 24, INK, FIELD)
        self.title.configure(text=title)
        self.detail.configure(text="")
        self.again.pack_forget()
        self.log.pack_forget()
        self.progress.set(0)
        self.progress.pack(fill="x", padx=60, pady=(4, 16))
        self._clear_log()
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
        self.progress.set(fraction)
        self.big.configure(text=f"{round(fraction * 100)} %")
        self.detail.configure(text=text)

    def _hold_gc(self) -> None:
        """Python limpia memoria en cualquier hilo. Si uno de trabajo borrara controles
        viejos, quedaría esperando a la ventana: se limpia aquí y se pausa mientras haya hilos."""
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
        self.busy = self.changing = False
        self._conclude(BAD, t("Could not finish"), message, t("Examine again"))
        self._refresh()

    def _conclude(self, level: str, title: str, detail: str, button: str) -> None:
        """Pantalla final. Debe verse de lejos que ya terminó."""
        self._show_panel()
        self.progress.pack_forget()
        symbol = {GOOD: "✓", WARN: "!", BAD: "✕"}[level]
        self._mark(symbol, 44, CARD, LEVEL_COLORS[level])
        self.title.configure(text=title)
        self.detail.configure(text=detail)
        self.again.configure(text=button)
        self.again.pack(before=self.log if self.log.winfo_manager() else None, pady=(0, 16))

    # --- Acciones ----------------------------------------------------------

    @property
    def _profile(self) -> str:
        return next(key for key, name in PROFILE_NAMES.items() if t(name) == self.profile.get())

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
            self._show_findings(diagnose(self.facts), recommend(self.facts))
            self._open_tab(0)

        self._work(t("Examining the phone"), job, done)

    @staticmethod
    def _plan(adb: Adb, facts: Facts, profile: str) -> list[list[Action]]:
        return [*app_actions(facts, profile), tuning_actions(adb, facts, profile)]

    def replan(self, keep_selection: bool = False) -> None:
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
            self._open_tab(self.tab)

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
        adb, facts, measuring = self.adb, self.facts, bool(self.measuring.get())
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
        self._show_log()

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
            self._restore_view()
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
            left = len(session.undoable)
            if left:
                self._conclude(
                    WARN, t("Could not undo {changes}", changes=count_text(left)),
                    t("You can try again."), t("Examine again")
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
        self._show_log()

    # --- Monitor en vivo ---------------------------------------------------

    def toggle_monitor(self) -> None:
        if self.watching:
            self.stop_monitor()
        elif not self.busy:
            self.start_monitor()

    def start_monitor(self, interval: float = DEFAULT_INTERVAL) -> None:
        if self.busy or self.watching:
            return
        stop = self.watching = threading.Event()
        self.watch_id += 1
        ident, adb = self.watch_id, self.adb
        self.readings = 0
        self._show_live()
        self.live_status.configure(text=t("Looking for the phone"), text_color=SOFT)
        self._hold_gc()
        self._refresh()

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
            self._restore_view()
        self._refresh()

    def _monitor_phone(self, ident: int, name: str) -> None:
        if ident == self.watch_id and name:
            self.live_phone.configure(text=name)
            if self.facts is None:
                self.phone.configure(text=name)

    def _monitor_show(self, ident: int, reading: Any) -> None:
        if ident != self.watch_id:
            return
        self.readings += 1
        if self.readings % COLLECT_EVERY == 0:
            gc.collect()  # aquí, en el hilo de la ventana, es seguro
        rows = gauges(reading)
        if [row.key for row in rows] != list(self.tiles):
            self._build_tiles(rows)
        for row in rows:
            self._update_tile(self.tiles[row.key], row)
        self.live_status.configure(
            text=t("Updates every {seconds} s. It only reads: it changes nothing.", seconds=f"{DEFAULT_INTERVAL:g}"),
            text_color=SOFT,
        )

    def _monitor_lost(self, ident: int) -> None:
        if ident == self.watch_id:
            self.live_status.configure(
                text=t("The phone disconnected. Waiting for it to come back..."), text_color=LEVEL_COLORS[WARN]
            )

    def _monitor_failed(self, ident: int, message: str) -> None:
        if ident != self.watch_id:
            return
        self.stop_monitor(restore=False)
        self._conclude(BAD, t("Could not start the monitor"), message, t("Examine phone"))

    def _show_live(self) -> None:
        self.proposal.pack_forget()
        self.panel.pack_forget()
        for child in self.grid.winfo_children():
            child.destroy()
        self.tiles = {}
        self.live_phone.configure(text="")
        self.live.pack(fill="both", expand=True, padx=10, pady=10)

    def _columns(self) -> int:
        # Al abrir, el ancho aún no llegó por <Configure>: se mide directamente.
        width = self.width or round(self.right.winfo_width() / self.root._get_window_scaling())
        return 3 if width >= 620 else 2

    def _build_tiles(self, rows: list[Gauge]) -> None:
        for child in self.grid.winfo_children():
            child.destroy()
        self.tiles = {}
        for row in rows:
            card = ctk.CTkFrame(self.grid, fg_color=BG, corner_radius=16)
            name = self._label(card, row.label, 12, color=SOFT)
            name.pack(anchor="w", padx=14, pady=(12, 0))
            value = self._label(card, "", 24, True)
            value.pack(anchor="w", padx=14)
            tile: dict[str, Any] = {"card": card, "value": value, "bar": None}
            if row.fraction is not None:
                tile["bar"] = ctk.CTkProgressBar(card, height=6, corner_radius=3, fg_color=FIELD)
                tile["bar"].pack(fill="x", padx=14, pady=(2, 4))
            tile["detail"] = self._label(card, "", 12, color=SOFT, wraplength=180)
            tile["detail"].pack(anchor="w", padx=14, pady=(0, 12))
            self.tiles[row.key] = tile
        self._place_tiles()

    def _place_tiles(self) -> None:
        self.columns = self._columns()
        for column in range(3):
            used = column < self.columns
            self.grid.grid_columnconfigure(column, weight=1 if used else 0, uniform="tile" if used else "")
        for number, tile in enumerate(self.tiles.values()):
            tile["card"].grid(row=number // self.columns, column=number % self.columns, sticky="nsew", padx=5, pady=5)

    def _update_tile(self, tile: dict[str, Any], row: Gauge) -> None:
        tone = LEVEL_COLORS[WARN] if row.alert else INK
        tile["value"].configure(text=row.value, text_color=tone)
        tile["detail"].configure(text=row.detail or " ")
        if tile["bar"] is not None and row.fraction is not None:
            tile["bar"].configure(progress_color=LEVEL_COLORS[WARN] if row.alert else ACCENT)
            tile["bar"].set(max(0.0, min(row.fraction, 1.0)))

    # --- Presentación ------------------------------------------------------

    def _ask(self, title: str, detail: str, lines: list[str], button: str, accept: Callable[[], None]) -> None:
        """Hoja de confirmación dentro de la propia ventana."""
        self._dismiss()
        self.sheet = ctk.CTkFrame(self.root, fg_color=BG, corner_radius=0)
        self.sheet.place(relx=0, rely=0, relwidth=1, relheight=1)
        card = ctk.CTkFrame(self.sheet, fg_color=CARD, corner_radius=24)
        card.place(relx=0.5, rely=0.5, anchor="center")
        self._label(card, title, 20, True, justify="center").pack(padx=36, pady=(28, 4))
        self._label(card, detail, 13, color=SOFT, justify="center", wraplength=420).pack(padx=36)
        if lines:
            box = ctk.CTkTextbox(
                card, width=440, height=min(40 + 22 * len(lines), 280), fg_color=BG, text_color=INK,
                corner_radius=14, font=self._font(13), wrap="word",
            )
            box.insert("1.0", "\n".join(lines))
            box.configure(state="disabled")
            box.pack(padx=28, pady=(16, 0))
        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.pack(pady=22)

        def accepted() -> None:
            self._dismiss()
            accept()

        self._button(buttons, t("Cancel"), self._dismiss).pack(side="left", padx=6)
        self.accept_button = self._button(buttons, button, accepted, main=True)
        self.accept_button.pack(side="left", padx=6)

    def _dismiss(self) -> None:
        if self.sheet is not None:
            self.sheet.destroy()
            self.sheet = None

    def _show_panel(self) -> None:
        self.proposal.pack_forget()
        self.live.pack_forget()
        self.panel.pack(fill="both", expand=True, padx=14, pady=14)

    def _show_log(self) -> None:
        self._color_log()
        self.log.pack(fill="both", expand=True, padx=6, pady=(0, 4))

    def _show_welcome(self) -> None:
        self._show_panel()
        self._mark("USB", 24, INK, FIELD)
        self.title.configure(text=t("Connect the phone by USB"))
        self.detail.configure(
            text=t("Unlock it, turn on USB debugging, and click Examine phone.")
            + "\n" + t("Examining only reads: it changes nothing.")
        )

    def _restore_view(self) -> None:
        if any(self.actions):
            self._open_tab(self.tab)
        else:
            self._show_welcome()
            self.progress.pack_forget()

    def _open_tab(self, index: int) -> None:
        self.tab = index
        self.panel.pack_forget()
        self.live.pack_forget()
        self.proposal.pack(fill="both", expand=True, padx=10, pady=10)
        self._refresh()
        self._draw_list()

    def _draw_list(self) -> None:
        self.drawing += 1
        current = self.drawing
        for child in self.list.winfo_children():
            child.destroy()
        self.row_labels = []
        self.list._parent_canvas.yview_moveto(0)
        pending = list(self.actions[self.tab])
        if not pending:
            self._label(self.list, t("There is nothing to suggest here."), color=SOFT).pack(pady=40)
            return

        def draw() -> None:
            if current != self.drawing:
                return  # ya se cambió de pestaña
            for action in pending[:ROWS_PER_TICK]:
                self._row(action)
            del pending[:ROWS_PER_TICK]
            if pending:
                self.root.after(1, draw)

        draw()

    def _row(self, action: Action) -> None:
        row = ctk.CTkFrame(self.list, fg_color="transparent")
        row.pack(fill="x", padx=6)
        chosen = ctk.BooleanVar(self.root, action.selected)

        def toggle() -> None:
            action.selected = chosen.get()
            self._refresh()

        ctk.CTkCheckBox(
            row, text=action.title, variable=chosen, command=toggle, font=self._font(14, True), text_color=INK,
            checkbox_width=22, checkbox_height=22, corner_radius=11, border_width=2, border_color=SOFT,
            fg_color=ACCENT, hover_color=ACCENT_HOVER, checkmark_color="#ffffff",
        ).pack(anchor="w", padx=6, pady=(10, 0))
        text = t("Effect: {effect}", effect=action.impact)
        if action.note:
            text += "\n" + t("Use: {use}", use=action.note)
        label = self._label(row, text, 12, color=SOFT, wraplength=max(self.width - 100, 200))
        label.pack(anchor="w", padx=(38, 6), pady=(0, 10))
        self.row_labels.append(label)
        ctk.CTkFrame(row, height=1, fg_color=LINE).pack(fill="x", padx=(38, 6))

    def _refresh(self) -> None:
        count = len(self.chosen)
        state = "disabled" if self.busy else "normal"
        for control in (self.examine_button, self.undo_button, self.measuring, self.profile, self.language):
            control.configure(state=state)
        self.monitor_button.configure(
            state=state, text=t("Stop monitor") if self.watching else t("Live monitor")
        )
        ready = bool(count) and not self.busy
        self.apply_button.configure(
            state="normal" if ready else "disabled", fg_color=ACCENT if ready else OFF,
            text=t("Apply {changes}", changes=count_text(count)) if count else t("Apply"),
        )
        self.examine_button.configure(fg_color=OFF if self.busy else ACCENT)
        names = [f"{t(name)}  {sum(a.selected for a in group)}/{len(group)}"
                 for name, group in zip(TABS, self.actions, strict=True)]
        if self.tabs.cget("values") != names:
            self.tabs.configure(values=names)
        self.tabs.set(names[self.tab])
        self.hint.configure(text=t("Select what you want to change. You confirm at the end."))

    def _show_findings(self, findings: list[Finding], advice: list[Advice] | None = None) -> None:
        for child in self.findings.winfo_children():
            child.destroy()
        self._label(self.findings, t("Diagnosis"), 17, True).pack(anchor="w", padx=10, pady=(10, 4))
        if not findings:
            text = t("Here you will see the state of storage, memory, battery, and security.")
            self._label(self.findings, text, color=SOFT, wraplength=205).pack(anchor="w", padx=10)
        for finding in findings:
            card = ctk.CTkFrame(self.findings, fg_color=BG, corner_radius=14)
            card.pack(fill="x", padx=4, pady=5)
            level = f"●  {t(LEVEL_NAMES[finding.level])}"
            self._label(card, level, 11, True, LEVEL_COLORS[finding.level], height=18).pack(
                anchor="w", padx=14, pady=(10, 0)
            )
            last = 0 if finding.detail else 12
            self._label(card, finding.title, 13, True, wraplength=185).pack(anchor="w", padx=14, pady=(2, last))
            if finding.detail:
                detail = self._label(card, finding.detail, 12, color=SOFT, wraplength=185)
                detail.pack(anchor="w", padx=14, pady=(2, 12))
        if not advice:
            return
        self._label(self.findings, t("Recommendations"), 17, True).pack(anchor="w", padx=10, pady=(14, 4))
        for item in advice:
            card = ctk.CTkFrame(self.findings, fg_color=BG, corner_radius=14)
            card.pack(fill="x", padx=4, pady=5)
            self._label(card, item.title, 13, True, wraplength=185).pack(anchor="w", padx=14, pady=(10, 0))
            self._label(card, item.detail, 12, color=SOFT, wraplength=185).pack(anchor="w", padx=14, pady=(2, 12))
        note = self._label(self.findings, disclaimer(), 11, color=SOFT, wraplength=205)
        note.pack(anchor="w", padx=10, pady=(4, 10))

    def _color_log(self) -> None:
        dark = ctk.get_appearance_mode() == "Dark"
        for level, colors in LEVEL_COLORS.items():
            self.log.tag_config(level, foreground=colors[dark])

    def _write(self, text: str, tag: str = "") -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n", tag)
        self.log.configure(state="disabled")
        self.log.see("end")

    def _clear_log(self) -> None:
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def _close(self) -> None:
        self.stop_monitor(restore=False)
        if self.changing:
            self._ask(
                t("Close anyway?"), t("The phone has unfinished changes."), [], t("Close"), self.root.destroy
            )
        else:
            self.root.destroy()


def main() -> int:
    if not i18n.started():
        i18n.start()
    ctk.set_appearance_mode(load_theme())
    root = ctk.CTk()
    Window(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
