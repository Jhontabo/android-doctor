"""Comandos de Android Doctor."""

from __future__ import annotations

import argparse
import sys
import time

from . import __version__, i18n, ui
from .adb import Adb, AdbError, DeviceLost, NoAnswer, find_adb
from .advice import recommend
from .diagnosis import diagnose
from .facts import Facts, collect
from .i18n import t
from .measure import Measurement, compare, measure
from .monitor import DEFAULT_INTERVAL, Monitor, gauges, phone_name
from .plan import PROFILES, Action, app_actions, as_uninstall, tuning_actions
from .session import DONE, Session


def _connect(args: argparse.Namespace) -> Adb:
    adb = Adb(find_adb(), args.serial)
    adb.connect()
    return adb


def _examine(adb: Adb) -> Facts:
    print(t("Examining the phone. I only read, I don't change anything..."))
    facts = collect(adb)
    ui.show_diagnosis(facts, diagnose(facts))
    ui.show_advice(recommend(facts))
    return facts


def cmd_diagnose(args: argparse.Namespace) -> int:
    _examine(_connect(args))
    print("\n" + t("To choose what to improve: android-doctor optimize"))
    return 0


def _select(adb: Adb, facts: Facts, args: argparse.Namespace) -> list[Action]:
    factory, installed = app_actions(facts, args.profile)
    tuning = tuning_actions(adb, facts, args.profile)
    ui.choose(t("Preinstalled apps you can disable"), factory)
    title = t("Apps you installed and can disable (none is preselected)")
    if args.uninstall:
        title = t("Apps you installed and can uninstall (none is preselected)")
        installed = [as_uninstall(a) for a in installed]
    ui.choose(title, installed)
    ui.choose(t("Settings"), tuning)
    return [a for a in factory + installed + tuning if a.selected]


def _print_comparison(before: Measurement, after: Measurement) -> bool:
    """Muestra la comparación. Devuelve True si algo empeoró."""
    ui.heading(t("Before and after"))
    rows = compare(before, after)
    for row in rows:
        ui.compare_row(row.name[:33], row.before, row.after, row.verdict)
    print("\n" + t("'same' means the difference may be normal variation."))
    return any(row.verdict == "worse" for row in rows)


def cmd_optimize(args: argparse.Namespace) -> int:
    adb = _connect(args)
    facts = _examine(adb)
    actions = _select(adb, facts, args)
    if not actions:
        print("\n" + t("You did not choose any change. The phone stays the same."))
        return 0

    ui.heading(t("This is what I am going to do"))
    for action in actions:
        print(f"  - {action.summary}" + ("" if action.undo else f"  [{t('cannot be undone')}]"))

    if args.script_only:
        session = Session.create(adb.serial or "", facts.model, actions)
        print("\n" + t("Scripts created in {folder}. I did not change anything on the phone.", folder=session.folder))
        return 0
    if any(a.kind == "uninstall" for a in actions) and not ui.confirm(
        "\n" + t("You are about to uninstall apps. Their data will be lost forever."), t("DELETE")
    ):
        print(t("Cancelled. The phone stays the same."))
        return 1
    if not ui.confirm("\n" + t("Apply these changes?")):
        print(t("Cancelled. The phone stays the same."))
        return 1

    before = None
    if args.measure:
        print("\n" + t("Measuring before.") + " " + t("Don't touch the phone: I will open and close some apps."))
        before = measure(adb, facts.enabled)

    session = Session.create(adb.serial or "", facts.model, actions)
    ui.heading(t("Applying"))
    try:
        session.apply(adb, ui.show_result)
    except DeviceLost as exc:
        print(f"\n{exc}\n" + t("You can revert what was applied so far with: android-doctor undo"))
        return 2
    failed = sum(a.status != DONE for a in actions)  # también los que no respondieron a tiempo
    print("\n" + t("Changes applied: {done}. Failed: {failed}.", done=len(actions) - failed, failed=failed))

    if before:
        print("\n" + t("Measuring after.") + " " + t("Don't touch the phone: I will open and close some apps."))
        after = measure(adb, facts.enabled - {a.package for a in actions if a.kind != "restrict"})
        if _print_comparison(before, after) and session.undoable:
            if ui.confirm("\n" + t("Something got worse. Undo the changes?")):
                session.undo(adb, ui.show_result)
                return 0
    print("\n" + t("To go back: android-doctor undo {session}", session=session.folder.name))
    print(t("Restart the phone so it starts clean."))
    return 2 if failed else 0


def cmd_undo(args: argparse.Namespace) -> int:
    folders = Session.all()
    if args.session:
        folders = [f for f in folders if f.name == args.session]
        if not folders:
            raise AdbError(
                t("There is no session '{name}'. See the list with: android-doctor history", name=args.session)
            )
    adb = _connect(args)
    for folder in folders:
        try:
            session = Session.load(folder)
        except AdbError as exc:
            if args.session:
                raise
            print(exc, file=sys.stderr)
            continue  # una sesión dañada no debe impedir deshacer las demás
        if session.serial == adb.serial and session.undoable:
            break
    else:
        print(t("There are no changes to undo on this phone."))
        return 0
    ui.heading(t("Undo session {name}", name=session.folder.name))
    for action in session.undoable:
        print(f"  - {action.summary}")
    if not ui.confirm("\n" + t("Undo it?")):
        print(t("Cancelled."))
        return 1
    session.undo(adb, ui.show_result)
    if session.undoable:
        print("\n" + t("Some changes could not be undone. You can try again."))
        return 2
    print("\n" + t("Done. Uninstalled apps and cleared caches do not come back."))
    return 0


def cmd_history(_: argparse.Namespace) -> int:
    folders = Session.all()
    if not folders:
        print(t("There are no sessions yet."))
    for folder in folders:
        try:
            session = Session.load(folder)
        except AdbError as exc:
            print(f"{folder.name}  {exc}")
            continue
        print(f"{folder.name}  {session.model}  " + t("changes to undo: {count}", count=len(session.undoable)))
    return 0


def cmd_monitor(args: argparse.Namespace) -> int:
    adb = _connect(args)
    phone = phone_name(adb)
    interval = max(args.interval, 1.0)
    monitor = Monitor(adb)
    redraw = sys.stdout.isatty()
    readings = 0
    try:
        while not args.count or readings < args.count:
            started = time.monotonic()
            try:
                rows, waiting = gauges(monitor.read()), None
            except (DeviceLost, NoAnswer):
                monitor.reset()  # la CPU y la red se vuelven a calcular desde cero
                rows, waiting = [], t("The phone disconnected. Waiting for it to come back...")
            ui.show_monitor(phone, rows, waiting, interval, redraw)
            readings += 1
            if not args.count or readings < args.count:
                time.sleep(max(interval - (time.monotonic() - started), 0))
    except KeyboardInterrupt:
        print("\n" + t("Monitor stopped."))
    return 0


def cmd_window(_: argparse.Namespace) -> int:
    try:
        from .gui import main as open_window
    except ImportError as exc:
        needs = t("The window needs {name}. Install it with: pip install PySide6-Essentials", name=exc.name)
        raise AdbError(needs) from exc

    return open_window()


def cmd_mcp(_: argparse.Namespace) -> int:
    try:
        from .mcp_server import main as serve
    except ImportError as exc:
        raise AdbError(
            t("The MCP server needs {name}. Install it with: pip install \"android-doctor[mcp]\"", name=exc.name)
        ) from exc

    return serve()


# Los nombres en español siguen funcionando.
SPANISH_PROFILES = {"equilibrado": "balanced", "ligero": "lean", "mayor": "senior"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="android-doctor", description=t("Diagnose and lighten an Android phone, without root.")
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--lang", choices=i18n.available(), help=t("language of the messages"))
    device = argparse.ArgumentParser(add_help=False)
    device.add_argument("--serial", help=t("serial number, if several phones are connected"))
    commands = parser.add_subparsers(dest="command", required=True, metavar=t("command"))

    command = commands.add_parser(
        "diagnose", aliases=["diagnosticar"], parents=[device],
        help=t("examines the phone without changing anything"),
    )
    command.set_defaults(run=cmd_diagnose)

    command = commands.add_parser(
        "optimize", aliases=["optimizar"], parents=[device],
        help=t("lets you choose what to remove, and applies it"),
    )
    command.add_argument(
        "--profile", "--perfil", choices=PROFILES, default="balanced",
        type=lambda name: SPANISH_PROFILES.get(name, name),
        help="; ".join(f"{name}: {t(text)}" for name, text in PROFILES.items()).replace("%", "%%"),
    )
    command.add_argument(
        "--measure", "--medir", action="store_true", help=t("compares performance before and after")
    )
    command.add_argument(
        "--script-only", "--solo-guion", action="store_true", help=t("prepares the scripts without running them")
    )
    command.add_argument(
        "--uninstall", "--desinstalar", action="store_true",
        help=t("uninstalls your apps instead of disabling them (deletes their data)"),
    )
    command.set_defaults(run=cmd_optimize)

    command = commands.add_parser(
        "monitor", aliases=["monitorear"], parents=[device],
        help=t("shows the phone's battery, CPU, memory, and more, live. Only reads"),
    )
    command.add_argument(
        "--interval", "--intervalo", type=float, default=DEFAULT_INTERVAL,
        help=t("seconds between readings (at least 1)"),
    )
    command.add_argument(
        "--count", "--lecturas", type=int, default=0, help=t("stop after this many readings (default: never)")
    )
    command.set_defaults(run=cmd_monitor)

    command = commands.add_parser("undo", aliases=["deshacer"], parents=[device], help=t("reverts a session"))
    command.add_argument("session", nargs="?", help=t("the last one of this phone, by default"))
    command.set_defaults(run=cmd_undo)

    command = commands.add_parser("history", aliases=["historial"], help=t("lists the saved sessions"))
    command.set_defaults(run=cmd_history)

    command = commands.add_parser("window", aliases=["ventana"], help=t("opens the window"))
    command.set_defaults(run=cmd_window)

    command = commands.add_parser("mcp", help=t("lets AI agents like Claude Code and Codex use Android Doctor"))
    command.set_defaults(run=cmd_mcp)
    return parser


def main(argv: list[str] | None = None) -> int:
    ui.setup()
    # El idioma se elige antes, para que la ayuda ya salga traducida.
    early = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    early.add_argument("--lang")
    i18n.start(early.parse_known_args(argv)[0].lang)
    args = build_parser().parse_args(argv)
    try:
        return args.run(args)
    except AdbError as exc:
        print(t("Error: {error}", error=exc), file=sys.stderr)
        return 2
    except (KeyboardInterrupt, EOFError):
        print("\n" + t("Interrupted. If there were changes, revert them with: android-doctor undo"), file=sys.stderr)
        return 130
