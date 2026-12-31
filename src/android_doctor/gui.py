"""Interfaz gráfica. Usa el mismo motor que los comandos de terminal.

El teléfono se consulta en un hilo aparte para no congelar la ventana. Ese
hilo nunca toca los controles: deja mensajes en una cola que la ventana lee.
"""

from __future__ import annotations

import gc
import json
import queue
import threading
from collections.abc import Callable
from tkinter import font as tkfont
from typing import Any

import customtkinter as ctk

from .adb import Adb, AdbError, find_adb
from .diagnosis import BAD, GOOD, WARN, Finding, diagnose
from .facts import Facts, collect
from .measure import compare, measure
from .plan import PROFILES, Action, app_actions, tuning_actions
from .session import FAILED, Session, home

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

THEMES = {"Automático": "system", "Claro": "light", "Oscuro": "dark"}
TABS = ("Apps de fábrica", "Tus apps", "Ajustes")
ROWS_PER_TICK = 4  # dibujar 80 apps de golpe congelaría la ventana

Progress = Callable[[float, str], None]


def connect() -> Adb:
    adb = Adb(find_adb())
    adb.connect()
    return adb


def load_theme() -> str:
    try:
        name = json.loads((home() / "ajustes.json").read_text(encoding="utf-8"))["tema"]
    except (OSError, ValueError, KeyError, TypeError):
        return "Automático"
    return name if name in THEMES else "Automático"


def save_theme(name: str) -> None:
    try:
        home().mkdir(parents=True, exist_ok=True)
        (home() / "ajustes.json").write_text(json.dumps({"tema": name}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass  # recordar el tema no es imprescindible


def count_text(count: int) -> str:
    return f"{count} cambio" if count == 1 else f"{count} cambios"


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
        self.phone = self._label(names, "Ningún teléfono examinado", color=SOFT)
        self.phone.pack(anchor="w")
        self.examine_button = self._button(top, "Examinar teléfono", self.examine, main=True)
        self.examine_button.pack(side="right")
        self.theme = self._choice(top, list(THEMES), self._change_theme)
        self.theme.set(load_theme())
        self.theme.pack(side="right", padx=14)

        # Abajo primero, para que nunca lo tape la zona central.
        bottom = ctk.CTkFrame(self.root, fg_color=CARD, corner_radius=20)
        bottom.pack(side="bottom", fill="x", padx=24, pady=(14, 20))
        self._label(bottom, "Perfil", 12, color=SOFT).pack(side="left", padx=(18, 0))
        self.profile = self._choice(bottom, [name.capitalize() for name in PROFILES], lambda _: self.replan())
        self.profile.set("Equilibrado")
        self.profile.pack(side="left", padx=(8, 0), pady=13)
        self.measuring = ctk.CTkSwitch(
            bottom, text="Medir mejora", font=self._font(12), text_color=INK, progress_color=ACCENT,
            fg_color=("#c7c7cc", "#48484a"), button_color=("#63636a", "#ffffff"), button_hover_color=SOFT,
        )
        self.measuring.pack(side="left", padx=14)
        self.apply_button = self._button(bottom, "Aplicar", self.apply, main=True)
        self.apply_button.pack(side="right", padx=(8, 13))
        self.undo_button = self._button(bottom, "Deshacer", self.undo)
        self.undo_button.configure(width=96)
        self.undo_button.pack(side="right")

        middle = ctk.CTkFrame(self.root, fg_color="transparent")
        middle.pack(fill="both", expand=True, padx=24)
        self.findings = ctk.CTkScrollableFrame(
            middle, fg_color=CARD, corner_radius=20, width=236, scrollbar_button_color=CARD,
            scrollbar_button_hover_color=HOVER,
        )
        self.findings.pack(side="left", fill="y", padx=(0, 14))
        self.right = ctk.CTkFrame(middle, fg_color=CARD, corner_radius=20)
        self.right.pack(side="left", fill="both", expand=True)

        # La zona derecha muestra la propuesta o el progreso, nunca ambos.
        self.proposal = ctk.CTkFrame(self.right, fg_color="transparent")
        self.tabs = self._choice(self.proposal, list(TABS), self._change_tab)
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

        self.right.bind("<Configure>", self._fit)

    def _fit(self, _: Any) -> None:
        """Ajusta los textos al ancho disponible, también en media pantalla."""
        width = round(self.right.winfo_width() / self.root._get_window_scaling())
        if abs(width - self.width) < 8:
            return
        self.width = width
        self.title.configure(wraplength=max(width - 110, 200))
        self.detail.configure(wraplength=max(width - 110, 200))
        for label in self.row_labels:
            label.configure(wraplength=max(width - 100, 200))

    def _mark(self, text: str, size: int, color: Any, background: Any) -> None:
        self.badge.configure(fg_color=background)
        self.big.configure(text=text, font=self._font(size, True), text_color=color, fg_color=background)

    def _change_theme(self, name: str) -> None:
        ctk.set_appearance_mode(THEMES[name])
        save_theme(name)
        self._color_log()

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
        # Python limpia memoria en cualquier hilo. Si el de trabajo borrara controles
        # viejos, quedaría esperando a la ventana: se limpia aquí y se pausa hasta el final.
        gc.collect()
        gc.disable()

        def run() -> None:
            try:
                result = job(lambda fraction, text: self._post(self._advance, fraction, text))
            except AdbError as exc:
                self._post(self._failed, str(exc))
            except Exception as exc:  # un fallo inesperado no debe dejar la ventana bloqueada
                self._post(self._failed, f"Error inesperado: {type(exc).__name__}: {exc}")
            else:
                self._post(self._finished, done, result)

        threading.Thread(target=run, daemon=True).start()

    def _advance(self, fraction: float, text: str) -> None:
        self.progress.set(fraction)
        self.big.configure(text=f"{round(fraction * 100)} %")
        self.detail.configure(text=text)

    def _finished(self, done: Callable[[Any], None], result: Any) -> None:
        gc.enable()
        self.busy = self.changing = False
        done(result)
        self._refresh()

    def _failed(self, message: str) -> None:
        gc.enable()
        if self.changing:
            message += "\n\nSi algún cambio alcanzó a aplicarse, puedes revertirlo con 'Deshacer'."
        self.busy = self.changing = False
        self._conclude(BAD, "No se pudo completar", message, "Examinar de nuevo")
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
        return self.profile.get().lower()

    def examine(self) -> None:
        if self.busy:
            return
        profile = self._profile

        def job(progress: Progress) -> tuple[Adb, Facts, list[list[Action]]]:
            progress(0.02, "Buscando el teléfono")
            adb = self.connector()
            facts = collect(adb, progress=progress)
            progress(0.9, "Preparando la propuesta")
            return adb, facts, self._plan(adb, facts, profile)

        def done(result: tuple[Adb, Facts, list[list[Action]]]) -> None:
            self.adb, self.facts, self.actions = result
            self.phone.configure(text=f"{self.facts.brand} {self.facts.model}  ·  Android {self.facts.android}")
            self._show_findings(diagnose(self.facts))
            self._change_tab(TABS[0])

        self._work("Examinando el teléfono", job, done)

    @staticmethod
    def _plan(adb: Adb, facts: Facts, profile: str) -> list[list[Action]]:
        return [*app_actions(facts, profile), tuning_actions(adb, facts, profile)]

    def replan(self) -> None:
        if self.busy or self.adb is None or self.facts is None or not any(self.actions):
            return
        adb, facts, profile = self.adb, self.facts, self._profile

        def job(progress: Progress) -> list[list[Action]]:
            progress(0.3, PROFILES[profile])
            return self._plan(adb, facts, profile)

        def done(result: list[list[Action]]) -> None:
            self.actions = result
            self._change_tab(TABS[self.tab])

        self._work(f"Perfil {profile}", job, done)

    @property
    def chosen(self) -> list[Action]:
        return [a for group in self.actions for a in group if a.selected]

    def apply(self) -> None:
        if self.busy or not self.chosen or self.facts is None:
            return
        chosen = self.chosen
        self._ask(
            f"¿Aplico {count_text(len(chosen))}?",
            f"En {self.facts.brand} {self.facts.model}. Podrás deshacerlos, salvo el vaciado de caché.",
            [a.summary for a in chosen], "Aplicar", lambda: self._apply(chosen),
        )

    def _apply(self, chosen: list[Action]) -> None:
        adb, facts, measuring = self.adb, self.facts, bool(self.measuring.get())
        if adb is None or facts is None:
            return
        self.changing = True
        # Medir tarda mucho más que aplicar, así que se lleva casi toda la barra.
        start, end = (0.45, 0.55) if measuring else (0.0, 1.0)
        warning = "No toques el teléfono: abriré y cerraré algunas apps."

        def job(progress: Progress) -> tuple[int, list]:
            before = None
            if measuring:
                before = measure(
                    adb, facts.enabled, progress=lambda f: progress(f * start, f"Midiendo antes. {warning}")
                )
            session = Session.create(adb.serial or "", facts.model, chosen)
            session.apply(adb, self._report, self._steps(progress, len(chosen), start, end))
            rows = []
            if before:
                removed = {a.package for a in chosen if a.kind == "disable"}
                after = measure(
                    adb, facts.enabled - removed,
                    progress=lambda f: progress(end + f * (1 - end), f"Midiendo después. {warning}"),
                )
                rows = compare(before, after)
            return sum(a.status == FAILED for a in chosen), rows

        def done(result: tuple[int, list]) -> None:
            failed, rows = result
            if rows:
                self._write("\nAntes y después")
            for row in rows:
                tag = {"mejor": GOOD, "peor": BAD}.get(row.verdict, "")
                self._write(f"{row.name}: {row.before} → {row.after} ({row.verdict})", tag)
            self.actions = [[], [], []]
            text = "Ya puedes desconectar el teléfono. Reinícialo para que empiece limpio."
            if any(row.verdict == "peor" for row in rows):
                text += " Algo empeoró: puedes volver atrás con 'Deshacer'."
            if failed:
                self._conclude(WARN, f"Terminó, con {failed} de {len(chosen)} sin aplicar", text, "Examinar de nuevo")
            else:
                applied = "1 cambio aplicado" if len(chosen) == 1 else f"{len(chosen)} cambios aplicados"
                self._conclude(GOOD, f"Listo, {applied}", text, "Examinar de nuevo")

        self._work("Aplicando cambios", job, done)
        self._show_log()

    def _steps(self, progress: Progress, total: int, start: float, end: float) -> Callable[[Action], None]:
        """Avisa antes de cada cambio, para que se vea cuál está en marcha."""
        number = 0

        def starting(action: Action) -> None:
            nonlocal number
            progress(start + (end - start) * number / total, f"{number + 1} de {total}  ·  {action.title}")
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
            progress(0.3, "Buscando la última sesión de este teléfono")
            adb = self.connector()
            return adb, Session.latest(adb.serial or "")

        def done(result: tuple[Adb, Session | None]) -> None:
            adb, session = result
            if session is None:
                self._conclude(
                    GOOD, "No hay nada por deshacer", "Este teléfono no tiene cambios pendientes de revertir.",
                    "Examinar teléfono",
                )
                return
            self._restore_view()
            self._ask(
                f"¿Deshago {count_text(len(session.undoable))}?", "El teléfono volverá a como estaba antes.",
                [a.summary for a in session.undoable], "Deshacer", lambda: self._undo(adb, session),
            )

        self._work("Un momento", job, done)

    def _undo(self, adb: Adb, session: Session) -> None:
        self.changing = True
        total = len(session.undoable)

        def done(_: None) -> None:
            self.actions = [[], [], []]
            left = len(session.undoable)
            if left:
                self._conclude(
                    WARN, f"No se pudo deshacer {count_text(left)}", "Puedes volver a intentarlo.", "Examinar de nuevo"
                )
            else:
                self._conclude(GOOD, "Listo, todo deshecho", "El teléfono quedó como antes.", "Examinar de nuevo")

        self._work(
            "Deshaciendo cambios",
            lambda progress: session.undo(adb, self._report, self._steps(progress, total, 0.0, 1.0)),
            done,
        )
        self._show_log()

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

        self._button(buttons, "Cancelar", self._dismiss).pack(side="left", padx=6)
        self.accept_button = self._button(buttons, button, accepted, main=True)
        self.accept_button.pack(side="left", padx=6)

    def _dismiss(self) -> None:
        if self.sheet is not None:
            self.sheet.destroy()
            self.sheet = None

    def _show_panel(self) -> None:
        self.proposal.pack_forget()
        self.panel.pack(fill="both", expand=True, padx=14, pady=14)

    def _show_log(self) -> None:
        self._color_log()
        self.log.pack(fill="both", expand=True, padx=6, pady=(0, 4))

    def _show_welcome(self) -> None:
        self._show_panel()
        self._mark("USB", 24, INK, FIELD)
        self.title.configure(text="Conecta el teléfono por USB")
        self.detail.configure(
            text="Desbloquéalo, activa la depuración por USB y pulsa Examinar teléfono.\n"
            "Examinar solo lee: no cambia nada."
        )

    def _restore_view(self) -> None:
        if any(self.actions):
            self._change_tab(TABS[self.tab])
        else:
            self._show_welcome()
            self.progress.pack_forget()

    def _change_tab(self, name: str) -> None:
        # El botón muestra también el recuento: "Tus apps  0/79".
        self.tab = next(i for i, tab in enumerate(TABS) if name.startswith(tab))
        self.panel.pack_forget()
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
            self._label(self.list, "No hay nada que proponer aquí.", color=SOFT).pack(pady=40)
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
        text = f"Efecto: {action.impact}" + (f"\nUso: {action.note}" if action.note else "")
        label = self._label(row, text, 12, color=SOFT, wraplength=max(self.width - 100, 200))
        label.pack(anchor="w", padx=(38, 6), pady=(0, 10))
        self.row_labels.append(label)
        ctk.CTkFrame(row, height=1, fg_color=LINE).pack(fill="x", padx=(38, 6))

    def _refresh(self) -> None:
        count = len(self.chosen)
        state = "disabled" if self.busy else "normal"
        for control in (self.examine_button, self.undo_button, self.measuring, self.profile):
            control.configure(state=state)
        ready = bool(count) and not self.busy
        self.apply_button.configure(
            state="normal" if ready else "disabled", fg_color=ACCENT if ready else OFF,
            text=f"Aplicar {count_text(count)}" if count else "Aplicar",
        )
        self.examine_button.configure(fg_color=OFF if self.busy else ACCENT)
        names = [f"{name}  {sum(a.selected for a in group)}/{len(group)}"
                 for name, group in zip(TABS, self.actions, strict=True)]
        if self.tabs.cget("values") != names:
            self.tabs.configure(values=names)
        self.tabs.set(names[self.tab])
        self.hint.configure(text="Marca lo que quieras cambiar. Tú confirmas al final.")

    def _show_findings(self, findings: list[Finding]) -> None:
        for child in self.findings.winfo_children():
            child.destroy()
        self._label(self.findings, "Diagnóstico", 17, True).pack(anchor="w", padx=10, pady=(10, 4))
        if not findings:
            text = "Aquí verás el estado del almacenamiento, la memoria, la batería y la seguridad."
            self._label(self.findings, text, color=SOFT, wraplength=205).pack(anchor="w", padx=10)
        for finding in findings:
            card = ctk.CTkFrame(self.findings, fg_color=BG, corner_radius=14)
            card.pack(fill="x", padx=4, pady=5)
            level = f"●  {finding.level.capitalize()}"
            self._label(card, level, 11, True, LEVEL_COLORS[finding.level], height=18).pack(
                anchor="w", padx=14, pady=(10, 0)
            )
            last = 0 if finding.detail else 12
            self._label(card, finding.title, 13, True, wraplength=185).pack(anchor="w", padx=14, pady=(2, last))
            if finding.detail:
                detail = self._label(card, finding.detail, 12, color=SOFT, wraplength=185)
                detail.pack(anchor="w", padx=14, pady=(2, 12))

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
        if self.changing:
            self._ask(
                "¿Cerrar de todos modos?", "Hay cambios a medias en el teléfono.", [], "Cerrar", self.root.destroy
            )
        else:
            self.root.destroy()


def main() -> int:
    ctk.set_appearance_mode(THEMES[load_theme()])
    root = ctk.CTk()
    Window(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
