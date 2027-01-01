# Android Doctor

**English** · [Español](README.es.md) · [Website](https://jhontabo.github.io/android-doctor/)

Diagnose a slow Android phone, choose what to turn off, apply it, and **undo it** if you change your mind. No root required.

![Home screen with the phone summary in dark mode](docs/screenshots/en/dark.png)

> **Experimental (0.1).** Check [which phones it has been tested on](#tested-phones) and back up your photos before using it.

Available in **English and Spanish**. [Add your language](docs/translating.md) with a single file.

## Contents

- [What it does](#what-it-does)
- [Screenshots](#screenshots)
- [Installation](#installation)
- [Preparing the phone](#preparing-the-phone)
- [Using the window](#using-the-window)
- [Using the command line](#using-the-command-line)
- [Using it with AI agents](#using-it-with-ai-agents)
- [Profiles](#profiles)
- [Languages](#languages)
- [Safety](#safety)
- [Troubleshooting](#troubleshooting)
- [Tested phones](#tested-phones)
- [Development](#development)

## What it does

1. **Diagnoses** storage, RAM, battery, security patches, and what is using memory.
   It also gives **general recommendations**, such as replacing a worn battery or freeing up space. They are only a guide: if in doubt, take the phone to an expert.
2. **Suggests** preinstalled apps you can do without, apps you rarely use, and settings to change. It explains the effect of each one.
3. **Lets you choose.** Nothing changes until you confirm.
4. **Applies the changes.** It saves how to undo them first, then shows each step and tells you when it is done.
5. **Measures, if you want.** In the terminal, with `--measure`, it compares before and after, and warns you if something got worse.
6. **Shows live values.** The live monitor updates the battery, temperature, CPU, RAM, storage, network, and the open app every 2 seconds. It only reads.

## Screenshots

Taken with a simulated phone.

| Suggested changes | Confirmation |
|---|---|
| ![List of suggested changes](docs/screenshots/en/optimize.png) | ![Confirmation before applying](docs/screenshots/en/confirm.png) |

| Step-by-step progress | Final screen |
|---|---|
| ![Progress with percentage](docs/screenshots/en/progress.png) | ![Completion message](docs/screenshots/en/done.png) |

| Live monitor | Light mode |
|---|---|
| ![Live monitor with charts](docs/screenshots/en/monitor.png) | ![Home screen in light mode](docs/screenshots/en/light.png) |

## Installation

### Windows, without Python

Download `AndroidDoctor.exe` from the [releases page](https://github.com/Jhontabo/android-doctor/releases). You also need `adb`, from the [Android platform-tools](https://developer.android.com/tools/releases/platform-tools), in your `PATH`.

The file is not signed, so Windows may show a warning the first time.

### With Python

You need Python 3.10 or later and `adb`, which comes with the [Android platform-tools](https://developer.android.com/tools/releases/platform-tools).

```sh
git clone https://github.com/Jhontabo/android-doctor.git
cd android-doctor
pip install ".[ventana]"   # window and command line
```

For the command line only, with no dependencies, use `pip install .` instead.

### Building a Windows `.exe`

People who use the `.exe` do not need Python, but they do need `adb`.

```sh
pip install ".[ventana]" pyinstaller
pyinstaller --onefile --windowed --name AndroidDoctor --collect-data android_doctor packaging/window.py
```

The result is `dist/AndroidDoctor.exe`. It is not signed, so Windows may show a warning the first time.

## Preparing the phone

1. In **Settings > About phone**, tap **Build number** 7 times (on Xiaomi, tap **OS version**).
2. In **Developer options**, turn on **USB debugging**.
3. Connect the phone by USB, unlock it, and accept the prompt.

Turn USB debugging off when you finish.

## Using the window

```sh
android-doctor window
```

1. Click **Examine phone**. This only reads.
2. Review the tabs: **Preinstalled**, **Your apps**, and **Settings**. Some options are already selected.
3. Click **Apply**, review the list, and confirm.
4. Wait for the **Done** screen before unplugging the cable.

**Undo** reverts the last session on that phone. **Live monitor** shows the phone's values as they change, and **Stop monitor** goes back. At the top you can choose the language and the automatic, light, or dark theme.

## Using the command line

| Command | What it does |
|---|---|
| `android-doctor diagnose` | Examines the phone without changing anything |
| `android-doctor optimize` | Lets you choose, confirm, and apply changes |
| `android-doctor undo [session]` | Reverts the last session, or the one you name |
| `android-doctor history` | Lists saved sessions |
| `android-doctor monitor` | Shows battery, temperature, CPU, RAM, storage, network, and the open app, live. Only reads |
| `android-doctor window` | Opens the window |

Options for `optimize`:

| Option | Effect |
|---|---|
| `--profile` | `balanced`, `lean`, or `senior` (see [Profiles](#profiles)) |
| `--measure` | Compares performance before and after |
| `--script-only` | Creates the scripts without running them |
| `--uninstall` | Uninstalls your apps instead of disabling them, including the ones already disabled. **This deletes their data** |

`monitor` updates every 2 seconds until you press Ctrl+C. Change it with `--interval` (seconds, at least 1), or stop after a few readings with `--count`. If the cable comes loose, it waits for the phone to come back. Values a phone does not report are left out.

If several phones are connected, add `--serial`. If the command is not found, use `python -m android_doctor`.

## Using it with AI agents

Claude Code, Codex, and other agents can use Android Doctor through its MCP server: you ask in plain words, the agent examines the phone, suggests changes, and applies **only what you approve**. Every change takes two steps, a plan with a confirmation code and then the change, and is saved so you can undo it.

**Claude Code plugin** (server and skill together). It needs [uv](https://docs.astral.sh/uv/) and `adb`. Inside Claude Code, run:

```text
/plugin install android-doctor --marketplace Jhontabo/android-doctor
```

On versions older than 2.1.275, use `/plugin marketplace add Jhontabo/android-doctor` and then `/plugin install android-doctor@android-doctor`.

**Any agent, with pip:**

```sh
pip install "android-doctor[mcp] @ git+https://github.com/Jhontabo/android-doctor"
claude mcp add --scope user android-doctor -- android-doctor mcp   # Claude Code
codex mcp add android-doctor -- android-doctor mcp                 # Codex
```

The skill in [`plugins/android-doctor/skills/android-doctor`](plugins/android-doctor/skills/android-doctor/SKILL.md) teaches the agent the safe flow. Without the plugin, copy that folder to `~/.claude/skills/` for Claude Code, or to `~/.agents/skills/` for Codex.

Then try: *"Examine my phone and tell me what I can remove."* See [AI agents](docs/agents.md) for the tools and how they stay safe.

## Profiles

The window always uses **Balanced**, to keep it simple. In the terminal, choose one with `--profile`.

| Profile | What it does |
|---|---|
| **Balanced** | Removes what almost nobody uses |
| **Lean** | Also selects optional apps you have not opened in a while |
| **Senior** | For older adults: same as balanced, with larger text and icons |

## Languages

The program uses your system language if it is available, and English otherwise. Change it from the menu at the top of the window, or with `--lang` in the terminal:

```sh
android-doctor --lang es diagnose
```

Want another language? You do not need to program: copy one file, translate it, and open a pull request. See [docs/translating.md](docs/translating.md).

## Safety

- **It disables apps instead of uninstalling them.** Their data is kept.
- It does not offer to disable the keyboard, launcher, phone, SMS, or other components you are using.
- Banking apps it recognizes carry a warning and are never preselected.
- It does not touch photos, chats, contacts, or accounts.
- It does not connect to the internet or send any data.
- Sessions are stored in `~/.android-doctor`, with scripts that undo the changes without this tool. They include the phone's serial number, so do not publish them.

More details in [docs/safety.md](docs/safety.md).

## Troubleshooting

**The phone is not found.** Unlock it and accept the debugging prompt. If debugging was already on, turn it off and on again, and try another cable or port. If that does not help, run `adb kill-server`.

**The cable was disconnected halfway through.** Reconnect it and click **Undo**. The change that was in progress is reverted too.

**An app disappeared and I want it back.** Use **Undo**, or run `adb shell pm enable --user 0 package.name`.

**Some apps show up as a code such as `com.company.app`.** Android does not provide the visible name through `adb`. Only the most common ones are translated.

**Why doesn't it precompile apps or limit how many stay in memory?** We measured both on a Moto G8 Play and they were not worth it. WhatsApp opened 31% slower, and the limit freed about 30 MB at the cost of closing apps in use.

## Tested phones

| Phone | Diagnose | Apply | Undo |
|---|---|---|---|
| Xiaomi Redmi Note 12 Pro, Android 13 | Yes | Yes, 10 changes | Pending |
| Moto G8 Play, Android 10 | Pending | Pending | Pending |

The techniques and the app catalog come from optimizing that Moto G8 Play by hand. Applying and undoing are also tested with a simulated phone.

## Development

```sh
pip install -e ".[dev]"
pytest
ruff check .
```

Issues and pull requests are welcome in English or Spanish.

- [CONTRIBUTING.md](CONTRIBUTING.md): how to contribute and add apps
- [docs/translating.md](docs/translating.md): how to add a language
- [docs/architecture.md](docs/architecture.md): how the code is organized
- [docs/catalog.md](docs/catalog.md): how the app catalog works
- [CHANGELOG.md](CHANGELOG.md): change history

To regenerate the screenshots, run `python packaging/screenshots.py` (Windows only, requires `pillow`).

## Alternatives

[Universal Android Debloater NG](https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation) has a far larger catalog. If you only want to remove preinstalled apps, it is the better choice. Android Doctor focuses on diagnosing, explaining, and measuring.

## License

[MIT](LICENSE). Use it at your own risk.
