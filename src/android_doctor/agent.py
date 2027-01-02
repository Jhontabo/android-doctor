"""Android Doctor para agentes de IA (Claude Code, Codex y otros).

Son las mismas funciones de la ventana y la terminal, sin preguntas por teclado:
cada una recibe argumentos y devuelve un diccionario. El servidor MCP
(`mcp_server.py`) solo las publica.

Reglas que nada de aquí se salta:

- Examinar y proponer solo leen el teléfono.
- Aplicar y deshacer van en dos pasos. Sin `confirmation`, solo devuelven lo que
  harían y un código. El código depende del teléfono, del día y de la lista
  exacta de cambios: si algo cambia, deja de servir y no se toca nada.
- Solo se aplica lo que el motor propone, así que lo protegido (Play Store,
  servicios de Google, WhatsApp, el launcher, el teclado...) nunca entra.
- Antes de tocar el teléfono se guarda la sesión, para poder deshacer.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from collections.abc import Callable
from typing import Any

from . import __version__
from .adb import Adb, AdbError, DeviceLost, find_adb
from .advice import disclaimer, recommend
from .diagnosis import diagnose, gigabytes
from .facts import Facts, collect
from .monitor import Monitor, as_dict
from .plan import PROFILES, Action, app_actions, tuning_actions
from .session import DONE, RUNNING, Session
from .settings import home


class AgentError(AdbError):
    """Un pedido que no se puede cumplir. El mensaje es para el agente."""


def connect(serial: str | None = None) -> Adb:
    adb = Adb(find_adb(), serial or None)
    adb.connect()
    return adb


# Las pruebas lo cambian por un teléfono simulado.
_connect: Callable[[str | None], Adb] = connect


def change_id(action: Action) -> str:
    """Nombre estable de un cambio, igual entre una consulta y la siguiente."""
    if action.package:
        return f"{action.kind}:{action.package}"
    if action.kind == "setting":
        return "setting:" + action.apply.split()[3]  # settings put <espacio> <clave> <valor>
    return action.kind  # density, cache


def _describe(action: Action) -> dict[str, Any]:
    return {
        "id": change_id(action),
        "kind": action.kind,
        "title": action.summary,
        "effect": action.impact,
        "note": action.note,
        "preselected": action.selected,
        "can_undo": action.undo is not None,
    }


def _key() -> bytes:
    """Clave de esta computadora para firmar los códigos de confirmación."""
    path = home() / "clave-agentes"
    try:
        return bytes.fromhex(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        pass
    key = secrets.token_bytes(32)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(key.hex(), encoding="utf-8")
    except OSError:
        pass  # sin disco, los códigos valen mientras el servidor siga abierto
    return key


_KEY: bytes | None = None


def _code(*parts: Any) -> str:
    global _KEY
    _KEY = _KEY or _key()
    message = json.dumps(parts, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hmac.new(_KEY, message, hashlib.sha256).hexdigest()[:12]


def _check_profile(profile: str) -> None:
    if profile not in PROFILES:
        raise AgentError(f"Unknown profile {profile!r}. Use one of: {', '.join(PROFILES)}.")


def _proposals(adb: Adb, profile: str, uninstall: bool) -> tuple[Facts, list[Action]]:
    _check_profile(profile)
    facts = collect(adb, processes=False)
    factory, installed = app_actions(facts, profile, uninstall)
    return facts, factory + installed + tuning_actions(adb, facts, profile)


def list_phones() -> dict[str, Any]:
    """Teléfonos que ve adb, sin elegir ninguno."""
    devices = Adb(find_adb()).devices()
    result: dict[str, Any] = {"phones": [{"serial": d.serial, "state": d.state} for d in devices]}
    if not devices:
        result["hint"] = (
            "No phone found. Connect it with a data cable, unlock it and turn on USB debugging "
            "in Developer options."
        )
    elif any(d.state == "unauthorized" for d in devices):
        result["hint"] = "Ask the person to unlock the phone and accept 'Allow USB debugging?'."
    return result


def examine_phone(serial: str | None = None) -> dict[str, Any]:
    """Diagnóstico del teléfono. Solo lee."""
    adb = _connect(serial)
    facts = collect(adb, processes=False)
    advice = recommend(facts)
    return {
        "serial": adb.serial,
        "phone": f"{facts.brand} {facts.model}".strip(),
        "android": facts.android,
        "security_patch": facts.patch,
        "ram_total": gigabytes(facts.ram_total) if facts.ram_total else None,
        "storage_used_percent": facts.storage_percent,
        "storage_free": gigabytes(facts.storage_free) if facts.storage_free is not None else None,
        "battery_percent": facts.battery_level,
        "battery_cycles": facts.battery_cycles,
        "enabled_apps": len(facts.enabled),
        "apps_installed_by_the_person": len(facts.third_party),
        "findings": [{"level": f.level, "title": f.title, "detail": f.detail} for f in diagnose(facts)],
        "recommendations": [{"title": a.title, "detail": a.detail} for a in advice],
        "recommendations_note": disclaimer() if advice else None,
        "changed_anything": False,
    }


def live_stats(serial: str | None = None) -> dict[str, Any]:
    """Una lectura del monitor en vivo. Solo lee y tarda un par de segundos."""
    adb = _connect(serial)
    return {
        "stats": as_dict(Monitor(adb).read()),
        "note": "A single live reading. Values that the phone does not report are left out.",
    }


def propose_changes(
    serial: str | None = None, profile: str = "balanced", uninstall_installed_apps: bool = False
) -> dict[str, Any]:
    """Lo que se puede cambiar, con lo que el perfil marcaría. Solo lee."""
    adb = _connect(serial)
    _, actions = _proposals(adb, profile, uninstall_installed_apps)
    return {
        "serial": adb.serial,
        "profile": profile,
        "changes": [_describe(a) for a in actions],
        "changed_anything": False,
        "next": (
            "Show these to the person and let them choose. Then call apply_changes with the chosen ids "
            "(or none, for the preselected ones) and without confirmation, to get the exact plan."
        ),
    }


# 'unconfirmed': el teléfono no respondió a tiempo. Pudo aplicarse, y deshacer lo revierte.
_STATUS = {DONE: "done", RUNNING: "unconfirmed"}


def _undo_hint(session: Session) -> str:
    return f"To revert: call undo_changes with session={session.folder.name!r}, or run: android-doctor undo"


def apply_changes(
    change_ids: list[str] | None = None,
    profile: str = "balanced",
    uninstall_installed_apps: bool = False,
    confirmation: str | None = None,
    serial: str | None = None,
) -> dict[str, Any]:
    """Primero muestra el plan y un código. Solo con ese código lo aplica."""
    adb = _connect(serial)
    facts, actions = _proposals(adb, profile, uninstall_installed_apps)
    by_id = {change_id(a): a for a in actions}
    if change_ids is None:
        chosen = [a for a in actions if a.selected]
    else:
        unknown = [i for i in change_ids if i not in by_id]
        if unknown:
            raise AgentError(
                f"These changes are not available on this phone now: {', '.join(unknown)}. "
                "Protected apps and apps in use are never offered. Apps already disabled are only offered for "
                "uninstalling, if the person installed them and uninstall_installed_apps is on. "
                "Call propose_changes to see what is available."
            )
        chosen = [by_id[i] for i in dict.fromkeys(change_ids)]
    if not chosen:
        return {
            "applied": False, "changed_anything": False, "message": "No change was chosen. The phone stays the same."
        }

    code = _code("apply", adb.serial, facts.today, [(a.kind, a.apply, a.undo) for a in chosen])
    if confirmation != code:
        plan: dict[str, Any] = {
            "applied": False,
            "dry_run": True,
            "changed_anything": False,
            "serial": adb.serial,
            "would_do": [_describe(a) for a in chosen],
            "confirmation": code,
            "next": (
                "Nothing was changed. Show this list to the person, including which changes can't be undone. "
                "Only if they say yes, call apply_changes again with the same arguments and "
                f"confirmation={code!r}."
            ),
        }
        if confirmation:
            plan["warning"] = "That confirmation code does not match this plan (the phone or the list changed)."
        lost = [a.summary for a in chosen if a.undo is None]
        if lost:
            plan["cannot_be_undone"] = lost
        if any(a.kind == "uninstall" for a in chosen):
            plan["data_loss"] = "Uninstalling deletes those apps and their data forever."
        return plan

    session = Session.create(adb.serial or "", facts.model, chosen)  # antes de tocar el teléfono
    errors: dict[str, str] = {}
    try:
        session.apply(adb, lambda action, error: errors.__setitem__(change_id(action), error))
    except DeviceLost as exc:
        return {
            "applied": False,
            "changed_anything": True,
            "error": f"{exc} Some changes may be applied.",
            "session": session.folder.name,
            "undo": _undo_hint(session),
        }
    results = [
        {"id": change_id(a), "title": a.summary, "status": _STATUS.get(a.status, "failed"),
         "error": errors.get(change_id(a), "")}
        for a in chosen
    ]
    return {
        "applied": True,
        "changed_anything": True,
        "session": session.folder.name,
        "results": results,
        "failed": sum(r["status"] != "done" for r in results),
        "undo": _undo_hint(session),
        "next": "Suggest restarting the phone so it starts clean.",
    }


def _find_session(serial: str, name: str | None) -> Session | None:
    for folder in Session.all():
        if name and folder.name != name:
            continue
        try:
            session = Session.load(folder)
        except AdbError:
            if name:
                raise
            continue  # una sesión dañada no debe impedir deshacer las demás
        if session.serial == serial and session.undoable:
            return session
    if name and not any(f.name == name for f in Session.all()):
        raise AgentError(f"There is no session {name!r}. Call list_sessions to see them.")
    return None


def undo_changes(
    session: str | None = None, confirmation: str | None = None, serial: str | None = None
) -> dict[str, Any]:
    """Revierte una sesión de este teléfono, la última por defecto. También en dos pasos."""
    adb = _connect(serial)
    found = _find_session(adb.serial or "", session)
    if not found:
        return {"undone": False, "changed_anything": False, "message": "There are no changes to undo on this phone."}
    pending = found.undoable
    code = _code("undo", adb.serial, found.folder.name, [(a.kind, a.undo) for a in pending])
    if confirmation != code:
        plan = {
            "undone": False,
            "dry_run": True,
            "changed_anything": False,
            "session": found.folder.name,
            "would_undo": [a.summary for a in pending],
            "confirmation": code,
            "next": (
                "Nothing was changed. Show this list to the person. Only if they say yes, call undo_changes again "
                f"with session={found.folder.name!r} and confirmation={code!r}."
            ),
            "note": "Uninstalled apps and cleared caches do not come back.",
        }
        if confirmation:
            plan["warning"] = "That confirmation code does not match this session now."
        return plan
    errors: dict[str, str] = {}
    try:
        found.undo(adb, lambda action, error: errors.__setitem__(change_id(action), error))
    except DeviceLost as exc:
        return {"undone": False, "changed_anything": True, "error": f"{exc} You can try again.",
                "session": found.folder.name}
    failed = [{"id": key, "error": error} for key, error in errors.items() if error]
    return {
        "undone": not failed,
        "changed_anything": True,
        "session": found.folder.name,
        "failed": failed,
        "message": "Done. Uninstalled apps and cleared caches do not come back."
        if not failed else "Some changes could not be undone. You can try again.",
    }


def list_sessions() -> dict[str, Any]:
    """Sesiones guardadas en esta computadora, la más nueva primero."""
    sessions = []
    for folder in Session.all():
        try:
            session = Session.load(folder)
        except AdbError as exc:
            sessions.append({"session": folder.name, "error": str(exc)})
            continue
        sessions.append({
            "session": folder.name, "serial": session.serial, "phone": session.model,
            "changes": [a.summary for a in session.actions], "left_to_undo": len(session.undoable),
        })
    return {"sessions": sessions, "version": __version__}
