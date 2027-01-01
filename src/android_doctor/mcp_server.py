"""Servidor MCP: deja que Claude Code, Codex y otros agentes usen Android Doctor.

Necesita el SDK oficial de MCP: pip install "android-doctor[mcp]".
Se abre con: android-doctor mcp (habla por la entrada y salida estándar).
Toda la lógica está en agent.py; aquí solo se publica.
"""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import __version__, agent
from .adb import AdbError

INSTRUCTIONS = """\
Android Doctor diagnoses and lightens an Android phone connected by USB, without root, and can undo its changes.

Safe flow, always in this order:
1. examine_phone, live_stats and propose_changes only read the phone. Use them freely.
2. Show the person the proposed changes in plain words and let them choose. Never decide for them.
3. Call apply_changes WITHOUT confirmation. It changes nothing and returns the exact plan and a code.
4. Show that plan to the person, especially what can't be undone. Only after a clear yes, call apply_changes
   again with the same arguments plus that confirmation code.
5. Every applied change is saved in a session. undo_changes reverts it, with the same two steps.

examine_phone may return general recommendations. Present them as general advice, never as a diagnosis, and say
that an expert should check the phone if in doubt.

Never pass a confirmation code the person did not approve. Uninstalling deletes app data forever: only offer it
if the person asks. Protected apps (Play Store, Google services, WhatsApp, the launcher, the keyboard) are never
offered and can't be changed with these tools.
"""

server = MCPServer(name="android-doctor", title="Android Doctor", version=__version__, instructions=INSTRUCTIONS)

READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
CHANGE = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=False, open_world_hint=False)


def _call(function: Any, **arguments: Any) -> dict[str, Any]:
    try:
        return function(**arguments)
    except AdbError as exc:
        raise ToolError(str(exc)) from exc  # el agente lee el mensaje y puede explicarlo


@server.tool(annotations=READ)
def list_phones() -> dict[str, Any]:
    """List the Android phones that adb can see, with their serial and state. Changes nothing."""
    return _call(agent.list_phones)


@server.tool(annotations=READ)
def examine_phone(serial: str | None = None) -> dict[str, Any]:
    """Diagnose the connected phone: storage, RAM, battery, security patch, problems found and general
    recommendations (for example replacing a worn battery). Read-only.

    The recommendations are generic and based only on what the phone reports. When you share them, also share
    recommendations_note: the person should take the phone to an expert if in doubt.

    serial: only needed when several phones are connected (see list_phones).
    """
    return _call(agent.examine_phone, serial=serial)


@server.tool(annotations=READ)
def live_stats(serial: str | None = None) -> dict[str, Any]:
    """Read the phone's live values once: battery level, temperature and charging state, CPU use, RAM in use,
    storage, network speed, the app in the foreground and the time since it was restarted. Read-only and light.

    Values the phone does not report are left out. Call it again to see how they change.
    serial: only needed when several phones are connected (see list_phones).
    """
    return _call(agent.live_stats, serial=serial)


@server.tool(annotations=READ)
def propose_changes(
    profile: str = "balanced", uninstall_installed_apps: bool = False, serial: str | None = None
) -> dict[str, Any]:
    """List the changes Android Doctor can make on this phone, each with an id, its effect and whether it can be
    undone. Read-only: it changes nothing.

    profile: balanced (removes what almost nobody uses), lean (also optional apps not opened in a while) or
    senior (like balanced, with larger text and icons).
    uninstall_installed_apps: offer to uninstall the person's own apps instead of disabling them, including the ones
    already disabled. That deletes their data and can't be undone. Only use it if the person asks for it.
    """
    return _call(
        agent.propose_changes, serial=serial, profile=profile, uninstall_installed_apps=uninstall_installed_apps
    )


@server.tool(annotations=CHANGE)
def apply_changes(
    change_ids: list[str] | None = None,
    profile: str = "balanced",
    uninstall_installed_apps: bool = False,
    confirmation: str | None = None,
    serial: str | None = None,
) -> dict[str, Any]:
    """Apply changes chosen by the person. Works in two steps, and the first one changes nothing.

    Without confirmation it returns the exact plan and a confirmation code. Show the plan to the person. Only after
    they say yes, call again with the same arguments and that code. The code stops working if the phone or the list
    changes. Each applied change is saved in a session that undo_changes can revert.

    change_ids: ids from propose_changes. Leave empty for the ones the profile preselects.
    """
    return _call(
        agent.apply_changes, change_ids=change_ids, profile=profile,
        uninstall_installed_apps=uninstall_installed_apps, confirmation=confirmation, serial=serial,
    )


@server.tool(annotations=CHANGE)
def undo_changes(
    session: str | None = None, confirmation: str | None = None, serial: str | None = None
) -> dict[str, Any]:
    """Revert a saved session on this phone (the latest one by default). Two steps, like apply_changes: without
    confirmation it only shows what it would revert and a code. Uninstalled apps and cleared caches don't come back.
    """
    return _call(agent.undo_changes, session=session, confirmation=confirmation, serial=serial)


@server.tool(annotations=READ)
def list_sessions() -> dict[str, Any]:
    """List the sessions saved on this computer, newest first, with how many changes each has left to undo."""
    return _call(agent.list_sessions)


def main() -> int:
    server.run("stdio")
    return 0
