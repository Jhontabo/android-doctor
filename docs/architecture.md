# Architecture

[Español](es/arquitectura.md)

The engine and the command line are plain Python with no dependencies. The window uses [Qt for Python (PySide6)](https://doc.qt.io/qtforpython-6/), and the server for AI agents uses the official [MCP SDK](https://github.com/modelcontextprotocol/python-sdk). Both are optional. Each module has one job:

| Module | Job |
|---|---|
| `adb.py` | Talks to the phone and retries if the cable drops |
| `parsers.py` | Interprets Android's output. Pure functions |
| `facts.py` | Collects the phone's state. Read-only |
| `diagnosis.py` | Turns data into findings |
| `advice.py` | General recommendations, only from data the phone reports |
| `catalog.py` | Known apps, and what is never touched |
| `plan.py` | Decides what to suggest. Runs nothing |
| `session.py` | Saves, applies, and undoes |
| `measure.py` | Measures and decides whether something improved |
| `monitor.py` | Live values, one cheap adb command per reading. Read-only |
| `i18n.py`, `settings.py` | Languages and preferences |
| `gui.py` | Window. Talks to the phone in another thread |
| `gui_style.py` | The window's look: colors, style sheet, and icons |
| `ui.py`, `cli.py` | Terminal and commands |
| `agent.py` | The same steps for AI agents, with no keyboard questions. Changes need a confirmation code |
| `mcp_server.py` | Publishes `agent.py` as an MCP server. See [AI agents](agents.md) |

## Decisions

- **Commands must be safe to repeat**, because they are retried after a disconnection.
- **Only the main user is touched (`--user 0`).** Work profiles and dual apps are left alone.
- **Missing data is `None`**, never a guess. Formats change between brands.
- **Launch times use the median** of several cold starts, without the first one. Differences under 15% count as noise.
- **The window never freezes.** The phone is read in another thread that only sends functions to the window through a Qt signal. Automatic garbage collection is paused meanwhile, because Qt widgets must not be freed from that thread.
- **Stored data does not depend on the language.** File names and states inside a session never change, even if some are in Spanish.
- **Tests use a simulated phone** (`tests/conftest.py`) and block any real program.

Code comments are still mostly in Spanish. Translating them is a good first contribution.
