"""Decide qué cambios proponer. No ejecuta nada."""

from __future__ import annotations

import shlex
from dataclasses import asdict, dataclass
from datetime import date

from . import catalog, parsers
from .adb import Adb
from .facts import Facts

PROFILES = {
    "equilibrado": "Quita lo que casi nadie usa.",
    "ligero": "Además marca lo opcional que lleva tiempo sin abrirse.",
    "mayor": "Como equilibrado, con letra e iconos más grandes.",
}
RECENT_DAYS = 30


@dataclass
class Action:
    kind: str  # disable | uninstall | restrict | setting | density | cache
    title: str
    impact: str
    apply: str
    undo: str | None
    package: str | None = None
    note: str = ""
    selected: bool = False
    status: str = "pendiente"

    @property
    def summary(self) -> str:
        verbs = {"disable": "Desactivar ", "uninstall": "Desinstalar "}
        return verbs.get(self.kind, "") + self.title

    def to_dict(self) -> dict:
        return asdict(self)


def days_since(facts: Facts, package: str) -> int | None:
    """Días desde el último uso, o None si no hay datos de esa app."""
    used = facts.usage.get(package)
    if not used or not used.last_used:
        return None
    try:
        return (date.fromisoformat(facts.today) - date.fromisoformat(used.last_used)).days
    except ValueError:
        return None


def usage_note(facts: Facts, package: str) -> str:
    if not any(u.launches for u in facts.usage.values()):
        return "sin datos de uso"
    days = days_since(facts, package)
    if days is None:
        return "sin aperturas registradas"
    if days <= 0:
        return "usada hoy"
    return "usada ayer" if days == 1 else f"última vez hace {days} días"


def disable(package: str, title: str, impact: str) -> Action:
    if not catalog.PACKAGE_NAME.fullmatch(package):
        raise ValueError(f"Nombre de paquete no válido: {package!r}")
    name = shlex.quote(package)
    return Action(
        "disable", title, impact,
        apply=f"pm disable-user --user 0 {name}",
        undo=f"pm enable --user 0 {name}",
        package=package,
    )


def as_uninstall(action: Action) -> Action:
    """Versión sin vuelta atrás de desactivar una app instalada por la persona."""
    return Action(
        "uninstall", action.title, "Se borran la app y sus datos. No se puede deshacer.",
        apply=f"pm uninstall --user 0 {shlex.quote(action.package or '')}",
        undo=None, package=action.package, note=action.note, selected=action.selected,
    )


def touchable(facts: Facts, package: str) -> bool:
    return (
        package in facts.enabled
        and package not in facts.in_use
        and not catalog.is_protected(package)
        and bool(catalog.PACKAGE_NAME.fullmatch(package))
    )


def app_actions(facts: Facts, profile: str) -> tuple[list[Action], list[Action]]:
    """Devuelve (apps de fábrica conocidas, apps instaladas por la persona)."""
    has_usage = any(u.launches for u in facts.usage.values())
    factory = []
    known = set()
    for entry in catalog.load():
        known.add(entry.id)
        if not touchable(facts, entry.id):
            continue
        action = disable(entry.id, entry.name, entry.impact)
        action.note = usage_note(facts, entry.id)
        days = days_since(facts, entry.id)
        recent = days is not None and days <= RECENT_DAYS
        wanted = entry.level == "recommended" or (
            entry.level == "optional" and profile == "ligero" and has_usage
        )
        action.selected = wanted and entry.tested and not recent
        if not entry.tested:
            action.note += "; sin probar por el proyecto"
        factory.append(action)

    installed = []
    for package in facts.third_party - known:
        if not touchable(facts, package):
            continue
        action = disable(package, catalog.display_name(package), "La app desaparece del menú, pero conserva sus datos.")
        action.note = usage_note(facts, package)
        if catalog.handles_money(package):
            action.note += "; MANEJA DINERO"
        installed.append(action)
    installed.sort(key=lambda a: (-(days_since(facts, a.package or "") or 10**6), a.title))
    return factory, installed


def _setting(adb: Adb, namespace: str, key: str, value: str, title: str, impact: str) -> Action | None:
    current = adb.shell(f"settings get {namespace} {key}").strip()
    if current == value:
        return None
    if current in ("", "null"):
        undo = f"settings delete {namespace} {key}"
    else:
        undo = f"settings put {namespace} {key} {shlex.quote(current)}"
    return Action("setting", title, impact, f"settings put {namespace} {key} {value}", undo, selected=True)


def tuning_actions(adb: Adb, facts: Facts, profile: str) -> list[Action]:
    actions: list[Action | None] = [
        _setting(adb, "global", key, "0.5", f"Animaciones más rápidas ({label})", "Ninguno.")
        for key, label in (
            ("window_animation_scale", "ventanas"),
            ("transition_animation_scale", "transiciones"),
            ("animator_duration_scale", "efectos"),
        )
    ]
    for package, name in (
        ("com.facebook.katana", "Facebook"),
        ("com.facebook.lite", "Facebook Lite"),
        ("com.zhiliaoapp.musically", "TikTok"),
        ("com.zhiliaoapp.musically.go", "TikTok Lite"),
    ):
        if package not in facts.enabled:
            continue
        mode = parsers.appop_mode(adb.shell(f"cmd appops get {package} RUN_ANY_IN_BACKGROUND"))
        if mode != "ignore":
            actions.append(Action(
                "restrict", f"Limitar {name} en segundo plano", "Sus avisos pueden llegar tarde.",
                f"cmd appops set {package} RUN_ANY_IN_BACKGROUND ignore",
                f"cmd appops set {package} RUN_ANY_IN_BACKGROUND {mode}",
                package=package, selected=True,
            ))
    if profile == "mayor":
        actions.append(_setting(adb, "system", "font_scale", "1.15", "Letra 15 % más grande", "Ninguno."))
        sizes = parsers.density(adb.shell("wm density"))
        if sizes and sizes[1] is None:
            larger = round(sizes[0] * 1.07)
            actions.append(Action(
                "density", "Iconos y botones 7 % más grandes", "Cabe un poco menos en pantalla.",
                f"wm density {larger}", "wm density reset", selected=True,
            ))
    actions.append(Action(
        "cache", "Vaciar la caché de las apps",
        "No borra datos ni sesiones. Las apps la vuelven a crear con el uso.",
        "pm trim-caches 64G", None, selected=(facts.storage_percent or 0) >= 70,
    ))
    return [a for a in actions if a]
