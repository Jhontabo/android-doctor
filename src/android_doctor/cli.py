"""Comandos de Android Doctor."""

from __future__ import annotations

import argparse
import sys

from . import __version__, ui
from .adb import Adb, AdbError, DeviceLost, find_adb
from .diagnosis import diagnose
from .facts import Facts, collect
from .measure import Measurement, compare, measure
from .plan import PROFILES, Action, app_actions, as_uninstall, tuning_actions
from .session import FAILED, Session


def _connect(args: argparse.Namespace) -> Adb:
    adb = Adb(find_adb(), args.serial)
    adb.connect()
    return adb


def _examine(adb: Adb) -> Facts:
    print("Examinando el teléfono. Solo leo, no cambio nada...")
    facts = collect(adb)
    ui.show_diagnosis(facts, diagnose(facts))
    return facts


def cmd_diagnose(args: argparse.Namespace) -> int:
    _examine(_connect(args))
    print("\nPara elegir qué mejorar: android-doctor optimizar")
    return 0


def _select(adb: Adb, facts: Facts, args: argparse.Namespace) -> list[Action]:
    factory, installed = app_actions(facts, args.perfil)
    tuning = tuning_actions(adb, facts, args.perfil)
    ui.choose("Apps de fábrica que se pueden desactivar", factory)
    verb = "desinstalar" if args.desinstalar else "desactivar"
    if args.desinstalar:
        installed = [as_uninstall(a) for a in installed]
    ui.choose(f"Apps instaladas que puedes {verb} (ninguna viene marcada)", installed)
    ui.choose("Ajustes", tuning)
    return [a for a in factory + installed + tuning if a.selected]


def _print_comparison(before: Measurement, after: Measurement) -> bool:
    """Muestra la comparación. Devuelve True si algo empeoró."""
    ui.heading("Antes y después")
    rows = compare(before, after)
    for row in rows:
        ui.compare_row(row.name[:33], row.before, row.after, row.verdict)
    print("\n'igual' significa que la diferencia puede ser variación normal.")
    return any(row.verdict == "peor" for row in rows)


def cmd_optimize(args: argparse.Namespace) -> int:
    adb = _connect(args)
    facts = _examine(adb)
    actions = _select(adb, facts, args)
    if not actions:
        print("\nNo elegiste ningún cambio. El teléfono queda igual.")
        return 0

    ui.heading("Esto es lo que voy a hacer")
    for action in actions:
        print(f"  - {action.summary}{'' if action.undo else '  [no se puede deshacer]'}")

    if args.solo_guion:
        session = Session.create(adb.serial or "", facts.model, actions)
        print(f"\nGuiones creados en {session.folder}. No cambié nada en el teléfono.")
        return 0
    if any(a.kind == "uninstall" for a in actions) and not ui.confirm(
        "\nVas a desinstalar apps y se perderán sus datos para siempre.", "BORRAR"
    ):
        print("Cancelado. El teléfono queda igual.")
        return 1
    if not ui.confirm("\n¿Aplico estos cambios?"):
        print("Cancelado. El teléfono queda igual.")
        return 1

    before = None
    if args.medir:
        print("\nMidiendo antes. No toques el teléfono; abriré algunas apps...")
        before = measure(adb, facts.enabled)

    session = Session.create(adb.serial or "", facts.model, actions)
    ui.heading("Aplicando")
    try:
        session.apply(adb, ui.show_result)
    except DeviceLost as exc:
        print(f"\n{exc}\nLo aplicado hasta ahora se puede revertir con: android-doctor deshacer")
        return 2
    failed = sum(a.status == FAILED for a in actions)
    print(f"\n{len(actions) - failed} cambios aplicados" + (f", {failed} no se pudieron." if failed else "."))

    if before:
        print("\nMidiendo después. No toques el teléfono...")
        after = measure(adb, facts.enabled - {a.package for a in actions if a.kind != "restrict"})
        if _print_comparison(before, after) and session.undoable:
            if ui.confirm("\nAlgo empeoró. ¿Deshago los cambios?"):
                session.undo(adb, ui.show_result)
                return 0
    print(f"\nPara volver atrás: android-doctor deshacer {session.folder.name}")
    print("Reinicia el teléfono para que empiece limpio.")
    return 2 if failed else 0


def cmd_undo(args: argparse.Namespace) -> int:
    folders = Session.all()
    if args.sesion:
        folders = [f for f in folders if f.name == args.sesion]
        if not folders:
            raise AdbError(f"No existe la sesión '{args.sesion}'. Mira la lista con: android-doctor historial")
    adb = _connect(args)
    for folder in folders:
        session = Session.load(folder)
        if session.serial == adb.serial and session.undoable:
            break
    else:
        print("No hay cambios por deshacer en este teléfono.")
        return 0
    ui.heading(f"Deshacer la sesión {session.folder.name}")
    for action in session.undoable:
        print(f"  - {action.summary}")
    if not ui.confirm("\n¿Lo deshago?"):
        print("Cancelado.")
        return 1
    session.undo(adb, ui.show_result)
    if session.undoable:
        print("\nAlgunos cambios no se pudieron deshacer. Puedes volver a intentarlo.")
        return 2
    print("\nListo. Lo desinstalado y la caché borrada no se recuperan.")
    return 0


def cmd_history(_: argparse.Namespace) -> int:
    folders = Session.all()
    if not folders:
        print("Todavía no hay sesiones.")
    for folder in folders:
        session = Session.load(folder)
        print(f"{folder.name}  {session.model}  {len(session.undoable)} cambios por deshacer")
    return 0


def cmd_window(_: argparse.Namespace) -> int:
    try:
        from .gui import main as open_window
    except ImportError as exc:
        raise AdbError(f"Falta {exc.name} para la ventana. Instálalo con: pip install customtkinter") from exc

    return open_window()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="android-doctor", description="Diagnostica y aligera un teléfono Android, sin root."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    device = argparse.ArgumentParser(add_help=False)
    device.add_argument("--serial", help="número de serie, si hay varios teléfonos conectados")
    commands = parser.add_subparsers(dest="command", required=True, metavar="comando")

    command = commands.add_parser("diagnosticar", parents=[device], help="examina el teléfono sin cambiar nada")
    command.set_defaults(run=cmd_diagnose)

    command = commands.add_parser("optimizar", parents=[device], help="eliges qué quitar y lo aplica")
    command.add_argument(
        "--perfil", choices=PROFILES, default="equilibrado",
        help="; ".join(f"{k}: {v}" for k, v in PROFILES.items()).replace("%", "%%"),
    )
    command.add_argument("--medir", action="store_true", help="compara el rendimiento antes y después")
    command.add_argument("--solo-guion", action="store_true", help="prepara los guiones sin ejecutarlos")
    command.add_argument(
        "--desinstalar", action="store_true",
        help="desinstala tus apps en vez de desactivarlas (borra sus datos)",
    )
    command.set_defaults(run=cmd_optimize)

    command = commands.add_parser("deshacer", parents=[device], help="revierte una sesión")
    command.add_argument("sesion", nargs="?", help="por defecto, la última de este teléfono")
    command.set_defaults(run=cmd_undo)

    command = commands.add_parser("historial", help="lista las sesiones guardadas")
    command.set_defaults(run=cmd_history)

    command = commands.add_parser("ventana", help="abre la interfaz gráfica")
    command.set_defaults(run=cmd_window)
    return parser


def main(argv: list[str] | None = None) -> int:
    ui.setup()
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except AdbError as exc:
        print(f"\nError: {exc}", file=sys.stderr)
        return 2
    except (KeyboardInterrupt, EOFError):
        print("\nInterrumpido. Si ya había cambios, reviértelos con: android-doctor deshacer", file=sys.stderr)
        return 130
