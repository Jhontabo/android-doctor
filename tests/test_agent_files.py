"""El plugin de Claude Code y el skill están bien armados."""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "android-doctor"
SKILL = PLUGIN / "skills" / "android-doctor" / "SKILL.md"


def frontmatter(text):
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert match, "SKILL.md must start with a --- block"
    return dict(line.split(": ", 1) for line in match[1].splitlines())


def test_marketplace_points_to_the_plugin():
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    [entry] = market["plugins"]
    manifest = json.loads((ROOT / entry["source"] / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert entry["name"] == manifest["name"] == "android-doctor"


def test_plugin_starts_the_mcp_server():
    server = json.loads((PLUGIN / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["android-doctor"]
    assert server["args"][-2:] == ["android-doctor", "mcp"]
    assert "android-doctor[mcp]" in server["args"][1]


def test_skill_has_name_and_description():
    fields = frontmatter(SKILL.read_text(encoding="utf-8"))
    assert fields["name"] == SKILL.parent.name
    assert 50 < len(fields["description"]) <= 1024


def test_skill_names_the_real_tools():
    server = pytest.importorskip("android_doctor.mcp_server")  # necesita el SDK de MCP
    import asyncio

    tools = {tool.name for tool in asyncio.run(server.server.list_tools())}
    named = set(re.findall(r"`(\w+_\w+)`", SKILL.read_text(encoding="utf-8")))
    assert tools <= named, "the skill should mention every tool"
    assert named & {"uninstall_installed_apps", "change_ids"}
    assert not {n for n in named if n.endswith(("_phone", "_phones", "_changes", "_sessions"))} - tools
