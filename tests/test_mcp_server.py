"""El servidor MCP publica las herramientas con las marcas correctas."""

import asyncio

import pytest

pytest.importorskip("mcp")

from android_doctor import agent, mcp_server  # noqa: E402

CHANGES = {"apply_changes", "undo_changes"}


def tools():
    return {tool.name: tool for tool in asyncio.run(mcp_server.server.list_tools())}


def test_herramientas_y_marcas():
    found = tools()
    assert set(found) == {"list_phones", "examine_phone", "propose_changes", "apply_changes", "undo_changes",
                          "list_sessions", "live_stats"}
    for name, tool in found.items():
        assert tool.annotations.read_only_hint == (name not in CHANGES), name
        assert tool.annotations.destructive_hint == (name in CHANGES), name
        assert tool.description
    assert "confirmation" in found["apply_changes"].input_schema["properties"]


def test_un_error_del_telefono_llega_como_mensaje(monkeypatch):
    def no_phone(serial):
        raise agent.AdbError("No phone is available.")

    monkeypatch.setattr(agent, "_connect", no_phone)
    with pytest.raises(mcp_server.ToolError, match="No phone"):
        mcp_server.examine_phone()


def test_aplicar_por_mcp_sin_codigo_no_cambia_nada(phone, monkeypatch):
    monkeypatch.setattr(agent, "_connect", lambda serial: phone)
    before = phone.snapshot()
    result = asyncio.run(mcp_server.server.call_tool("apply_changes", {}))
    assert phone.snapshot() == before
    assert "dry_run" in str(result)
