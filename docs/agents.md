# Using Android Doctor from an AI agent

[Español](es/agentes.md)

Android Doctor includes an [MCP](https://modelcontextprotocol.io) server, so agents like **Claude Code** and **Codex** can examine a phone, suggest changes, apply the ones you approve, and undo them. It is the same engine as the window and the command line, with the same rules.

## Install

You need Python 3.10 or later and `adb`, as for the [command line](../README.md#installation). The server uses the official MCP SDK, which is an optional extra:

```sh
pip install "android-doctor[mcp] @ git+https://github.com/Jhontabo/android-doctor"
```

From a clone, `pip install ".[mcp]"` does the same. Check it with `android-doctor mcp --help`.

## Connect it

**Claude Code**

```sh
claude mcp add --scope user android-doctor -- android-doctor mcp
```

**Codex**

```sh
codex mcp add android-doctor -- android-doctor mcp
```

Or add this to `~/.codex/config.toml`:

```toml
[mcp_servers.android-doctor]
command = "android-doctor"
args = ["mcp"]
```

Any other MCP client works the same way: the command is `android-doctor mcp`, over standard input and output. Add `--lang es` before `mcp` for messages in Spanish.

Connect the phone with USB debugging on, as in [Preparing the phone](../README.md#preparing-the-phone), and ask the agent something like *"Examine my phone and tell me what I can remove"*.

## Tools

| Tool | What it does | Changes the phone? |
|---|---|---|
| `list_phones` | Lists the phones adb can see | No |
| `examine_phone` | Storage, RAM, battery, security patch, problems found, and general recommendations | No |
| `live_stats` | One live reading: battery, temperature, charging, CPU, RAM, storage, network speed, and the open app | No |
| `propose_changes` | What can be changed, with an id, its effect, and whether it can be undone | No |
| `apply_changes` | Applies the chosen changes, in two steps | Only in the second step |
| `undo_changes` | Reverts a saved session, in two steps | Only in the second step |
| `list_sessions` | Sessions saved on this computer | No |

## How it stays safe

- **Two steps for every change.** Without a confirmation code, `apply_changes` and `undo_changes` change nothing: they return the exact plan and a code. The agent has to show you the plan and call again with that code. The code only works for that plan, on that phone, that day. If the phone or the list changes, nothing is applied and a new plan is shown.
- **Only what the engine proposes.** Protected apps (Play Store, Google services, WhatsApp), the launcher, the keyboard, and other apps in use are never offered, so an agent can't change them either.
- **Undo is saved first.** Each change is written to a session on disk before it touches the phone, as in the window. You can undo it from the agent, from the window, or with `android-doctor undo`.
- **Uninstalling is opt-in.** It is only offered when `uninstall_installed_apps` is on, and the plan warns that the data is lost. It also covers the person's apps that are already disabled.

Your agent also asks before running each tool, unless you allowed it. **Keep that prompt on for `apply_changes` and `undo_changes`**, so you approve every change yourself.
