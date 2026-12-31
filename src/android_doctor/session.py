"""Aplica cambios dejando siempre escrito cómo deshacerlos.

Cada optimización tiene una carpeta con `sesion.json` y los guiones de aplicar
y deshacer. Todo se escribe antes de tocar el teléfono: si se corta la luz o
el cable, la información para volver atrás ya está en el disco.
"""

from __future__ import annotations

import json
import os
import shlex
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from .adb import Adb, AdbError, DeviceLost
from .plan import Action

PENDING, RUNNING, DONE, FAILED, UNDONE = "pendiente", "en curso", "aplicado", "falló", "deshecho"


def home() -> Path:
    return Path(os.environ.get("ANDROID_DOCTOR_HOME") or Path.home() / ".android-doctor")


class Session:
    def __init__(self, folder: Path, serial: str, model: str, actions: list[Action]):
        self.folder = folder
        self.serial = serial
        self.model = model
        self.actions = actions

    @classmethod
    def create(cls, serial: str, model: str, actions: list[Action]) -> Session:
        base = home() / "sesiones"
        name = datetime.now().strftime("%Y%m%d-%H%M%S")
        folder, extra = base / name, 1
        while folder.exists():
            extra += 1
            folder = base / f"{name}-{extra}"
        folder.mkdir(parents=True)
        session = cls(folder, serial, model, actions)
        session.save()
        session.write_scripts()
        return session

    @classmethod
    def load(cls, folder: Path) -> Session:
        try:
            data = json.loads((folder / "sesion.json").read_text(encoding="utf-8"))
            return cls(folder, data["serial"], data["model"], [Action(**a) for a in data["actions"]])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise AdbError(f"No pude leer la sesión {folder.name}: {exc}") from exc

    @classmethod
    def all(cls) -> list[Path]:
        base = home() / "sesiones"
        if not base.is_dir():
            return []
        return sorted((p for p in base.iterdir() if (p / "sesion.json").is_file()), reverse=True)

    @classmethod
    def latest(cls, serial: str) -> Session | None:
        """La última sesión de este teléfono que aún tiene algo por deshacer."""
        for folder in cls.all():
            session = cls.load(folder)
            if session.serial == serial and session.undoable:
                return session
        return None

    def save(self) -> None:
        data = {
            "schema": 1,
            "serial": self.serial,
            "model": self.model,
            "actions": [a.to_dict() for a in self.actions],
        }
        temporary = self.folder / "sesion.json.tmp"
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.folder / "sesion.json")

    def write_scripts(self) -> None:
        undo = [(a.title, a.undo) for a in reversed(self.actions) if a.undo]
        for name, steps in (("aplicar", [(a.title, a.apply) for a in self.actions]), ("deshacer", undo)):
            bash = ["#!/bin/sh", f"# Android Doctor: {name}", ""]
            power = [f"# Android Doctor: {name}", ""]
            for title, command in steps:
                comment = "# " + " ".join(title.split())
                bash += [comment, f"adb -s {shlex.quote(self.serial)} shell {shlex.quote(command)}"]
                quoted = command.replace("'", "''")
                power += [comment, f"adb -s '{self.serial}' shell '{quoted}'"]
            (self.folder / f"{name}.sh").write_text("\n".join(bash) + "\n", encoding="utf-8", newline="\n")
            # Con BOM, porque Windows PowerShell 5.1 lee mal las tildes sin él.
            (self.folder / f"{name}.ps1").write_text("\n".join(power) + "\n", encoding="utf-8-sig")

    @property
    def undoable(self) -> list[Action]:
        """Cambios por deshacer. Uno 'en curso' pudo llegar a aplicarse."""
        return [a for a in reversed(self.actions) if a.undo and a.status in (DONE, RUNNING)]

    def apply(
        self, adb: Adb, report: Callable[[Action, str], None], starting: Callable[[Action], None] = lambda action: None
    ) -> None:
        for action in self.actions:
            if action.status != PENDING:
                continue
            starting(action)
            action.status = RUNNING
            self.save()
            error = _run(adb, action, action.apply)
            action.status = FAILED if error else DONE
            self.save()
            report(action, error)

    def undo(
        self, adb: Adb, report: Callable[[Action, str], None], starting: Callable[[Action], None] = lambda action: None
    ) -> None:
        if adb.serial != self.serial:
            raise AdbError("Esta sesión es de otro teléfono. Conecta el mismo que optimizaste.")
        for action in self.undoable:
            starting(action)
            error = _run(adb, action, action.undo or "", undoing=True)
            if not error:
                action.status = UNDONE
                self.save()
            report(action, error)


def _run(adb: Adb, action: Action, command: str, undoing: bool = False) -> str:
    """Ejecuta un cambio y comprueba el resultado. Devuelve el error, o ''.

    Una desconexión definitiva (DeviceLost) se propaga: el cambio queda 'en
    curso' y se podrá deshacer.
    """
    timeout = 180 if action.kind == "cache" else 60
    try:
        output = adb.shell(f"{command} 2>&1", timeout=timeout, check=True)
    except DeviceLost:
        raise
    except AdbError as exc:
        return str(exc)
    if action.kind == "disable":
        expected = "new state: enabled" if undoing else "new state: disabled"
        if expected not in output:
            return output.strip()[-200:] or "Android no confirmó el cambio."
    if action.kind == "uninstall" and "Success" not in output:
        return output.strip()[-200:] or "Android no confirmó la desinstalación."
    if "Exception" in output:
        return output.strip().splitlines()[0][:200]
    return ""
