"""Decide qué cambios proponer. No ejecuta nada."""

from __future__ import annotations

import shlex
from dataclasses import asdict, dataclass
from datetime import date

from . import catalog, parsers
from .adb import Adb
from .facts import Facts
from .i18n import N_, t

PROFILES = {
    "balanced": N_("Removes what almost nobody uses."),
    "lean": N_("Also selects optional apps you have not opened in a while."),
    "senior": N_("Like balanced, with larger text and icons."),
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
        if self.kind == "disable":
            return t("Disable {app}", app=self.title)
        if self.kind == "uninstall":
            return t("Uninstall {app}", app=self.title)
        return self.title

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
        return t("no usage data")
    days = days_since(facts, package)
    if days is None:
        return t("no recorded use")
    if days <= 0:
        return t("used today")
    return t("used yesterday") if days == 1 else t("last used {days} days ago", days=days)


def disable(package: str, title: str, impact: str) -> Action:
    if not catalog.PACKAGE_NAME.fullmatch(package):
        raise ValueError(t("Invalid package name: {name}", name=repr(package)))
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
        "uninstall", action.title, t("Deletes the app and its data. This can't be undone."),
        apply=f"pm uninstall --user 0 {shlex.quote(action.package or '')}",
        undo=None, package=action.package, note=action.note, selected=action.selected,
    )


def touchable(facts: Facts, package: str) -> bool:
    return (
        package not in facts.in_use
        and not catalog.is_protected(package)
        and bool(catalog.PACKAGE_NAME.fullmatch(package))
    )


def app_actions(facts: Facts, profile: str, uninstall: bool = False) -> tuple[list[Action], list[Action]]:
    """Devuelve (apps de fábrica conocidas, apps instaladas por la persona).

    Con `uninstall`, las de la persona se desinstalan en vez de desactivarse, e incluye las ya desactivadas.
    """
    has_usage = any(u.launches for u in facts.usage.values())
    factory = []
    known = set()
    for entry in catalog.load():
        known.add(entry.id)
        if entry.id not in facts.enabled or not touchable(facts, entry.id):
            continue
        action = disable(entry.id, t(entry.name), t(entry.impact))
        action.note = usage_note(facts, entry.id)
        days = days_since(facts, entry.id)
        recent = days is not None and days <= RECENT_DAYS
        wanted = entry.level == "recommended" or (
            entry.level == "optional" and profile == "lean" and has_usage
        )
        action.selected = wanted and entry.tested and not recent
        if not entry.tested:
            action.note += "; " + t("not tested by this project")
        factory.append(action)

    installed = []
    for package in facts.third_party - known:
        enabled = package in facts.enabled
        if not (enabled or uninstall) or not touchable(facts, package):
            continue
        action = disable(
            package, catalog.display_name(package), t("The app disappears from the menu but keeps its data.")
        )
        action.note = usage_note(facts, package)
        if catalog.handles_money(package):
            action.note += "; " + t("HANDLES MONEY")
        if not enabled:
            action.note += "; " + t("already disabled")
        installed.append(as_uninstall(action) if uninstall else action)
    installed.sort(key=lambda a: (-(days_since(facts, a.package or "") or 10**6), a.title))
    return factory, installed


def _number(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def _setting(
    adb: Adb, namespace: str, key: str, value: str, title: str, impact: str, raise_only: bool = False
) -> Action | None:
    """Propone cambiar un ajuste. Nunca lo lleva en contra de lo que la persona ya eligió.

    Las animaciones solo se acortan: si alguien las quitó (0), no se vuelven a poner.
    Con `raise_only`, el valor solo sube: un texto ya más grande no se achica.
    """
    current = adb.shell(f"settings get {namespace} {key}").strip()
    now, target = _number(current), float(value)
    if now is not None and (now >= target if raise_only else now <= target):
        return None
    if current in ("", "null"):
        undo = f"settings delete {namespace} {key}"
    else:
        undo = f"settings put {namespace} {key} {shlex.quote(current)}"
    return Action("setting", title, impact, f"settings put {namespace} {key} {value}", undo, selected=True)


def tuning_actions(adb: Adb, facts: Facts, profile: str) -> list[Action]:
    actions: list[Action | None] = [
        _setting(adb, "global", key, "0.5", t(title), t("None."))
        for key, title in (
            ("window_animation_scale", N_("Faster animations (windows)")),
            ("transition_animation_scale", N_("Faster animations (transitions)")),
            ("animator_duration_scale", N_("Faster animations (effects)")),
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
                "restrict", t("Limit {app} in the background", app=name), t("Its notifications may arrive late."),
                f"cmd appops set {package} RUN_ANY_IN_BACKGROUND ignore",
                f"cmd appops set {package} RUN_ANY_IN_BACKGROUND {mode}",
                package=package, selected=True,
            ))
    if profile == "senior":
        actions.append(
            _setting(adb, "system", "font_scale", "1.15", t("15% larger text"), t("None."), raise_only=True)
        )
        sizes = parsers.density(adb.shell("wm density"))
        if sizes and sizes[1] is None:
            larger = round(sizes[0] * 1.07)
            actions.append(Action(
                "density", t("7% larger icons and buttons"), t("Slightly less fits on the screen."),
                f"wm density {larger}", "wm density reset", selected=True,
            ))
    actions.append(Action(
        "cache", t("Clear app caches"),
        t("Does not delete data or sign you out. Apps rebuild it as you use them."),
        "pm trim-caches 64G", None, selected=(facts.storage_percent or 0) >= 70,
    ))
    return [a for a in actions if a]
