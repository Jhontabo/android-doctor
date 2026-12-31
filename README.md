# Android Doctor

**English** · [Español](README.es.md)

Diagnose a slow Android phone, choose what to turn off, apply it, and **undo it** if you change your mind. No root required.

![Suggested changes in dark mode](docs/capturas/propuesta-oscuro.png)

> **Experimental (0.1).** Check [which phones it has been tested on](#tested-phones) and back up your photos before using it.
>
> The app itself is currently in Spanish only. This guide gives the English meaning of each button and command.

## Contents

- [What it does](#what-it-does)
- [Screenshots](#screenshots)
- [Installation](#installation)
- [Preparing the phone](#preparing-the-phone)
- [Using the window](#using-the-window)
- [Using the command line](#using-the-command-line)
- [Profiles](#profiles)
- [Safety](#safety)
- [Troubleshooting](#troubleshooting)
- [Tested phones](#tested-phones)
- [Development](#development)

## What it does

1. **Diagnoses** storage, RAM, battery, security patches, and what is using memory.
2. **Suggests** preinstalled apps you can do without, apps you rarely use, and settings to change. It explains the effect of each one.
3. **Lets you choose.** Nothing changes until you confirm.
4. **Applies the changes.** It saves how to undo them first, then shows each step and tells you when it is done.
5. **Measures, if you want.** It compares before and after, and warns you if something got worse.

## Screenshots

Taken with a simulated phone.

| Light mode | Confirmation |
|---|---|
| ![Suggested changes in light mode](docs/capturas/propuesta-claro.png) | ![Confirmation before applying](docs/capturas/confirmar.png) |

| Step-by-step progress | Final screen |
|---|---|
| ![Progress with percentage](docs/capturas/progreso.png) | ![Completion message](docs/capturas/listo.png) |

## Installation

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
pyinstaller --onefile --windowed --name AndroidDoctor --collect-data android_doctor --collect-data customtkinter packaging/ventana.py
```

The result is `dist/AndroidDoctor.exe`. It is not signed, so Windows may show a warning the first time.

## Preparing the phone

1. In **Settings > About phone**, tap **Build number** 7 times (on Xiaomi, tap **OS version**).
2. In **Developer options**, turn on **USB debugging**.
3. Connect the phone by USB, unlock it, and accept the prompt.

Turn USB debugging off when you finish.

## Using the window

```sh
android-doctor ventana
```

1. Click **Examinar teléfono** (Examine phone). This only reads.
2. Review the tabs: **Apps de fábrica** (preinstalled apps), **Tus apps** (your apps), and **Ajustes** (settings). Some options are already selected.
3. Click **Aplicar** (Apply), review the list, and confirm.
4. Wait for the **Listo** (Done) screen before unplugging the cable.

**Deshacer** (Undo) reverts the last session on that phone. At the top you can choose the automatic, light, or dark theme.

## Using the command line

| Command | What it does |
|---|---|
| `android-doctor diagnosticar` | Examines the phone without changing anything |
| `android-doctor optimizar` | Lets you choose, confirm, and apply changes |
| `android-doctor deshacer [session]` | Reverts the last session, or the one you name |
| `android-doctor historial` | Lists saved sessions |
| `android-doctor ventana` | Opens the window |

Options for `optimizar`:

| Option | Effect |
|---|---|
| `--perfil` | `equilibrado`, `ligero`, or `mayor` (see [Profiles](#profiles)) |
| `--medir` | Compares performance before and after |
| `--solo-guion` | Creates the scripts without running them |
| `--desinstalar` | Uninstalls your apps instead of disabling them. **This deletes their data** |

If several phones are connected, add `--serial`. If the command is not found, use `python -m android_doctor`.

## Profiles

| Profile | What it does |
|---|---|
| **Equilibrado** (balanced) | Removes what almost nobody uses |
| **Ligero** (light) | Also selects optional apps you have not opened in a while |
| **Mayor** (older adults) | Same as balanced, with larger text and icons |

## Safety

- **It disables apps instead of uninstalling them.** Their data is kept.
- It does not offer to disable the keyboard, launcher, phone, SMS, or other components you are using.
- Banking apps it recognizes carry a warning and are never preselected.
- It does not touch photos, chats, contacts, or accounts.
- It does not connect to the internet or send any data.
- Sessions are stored in `~/.android-doctor`, with scripts that undo the changes without this tool. They include the phone's serial number, so do not publish them.

More details in [docs/seguridad.md](docs/seguridad.md) (Spanish).

## Troubleshooting

**The phone is not found.** Unlock it and accept the debugging prompt. If debugging was already on, turn it off and on again, and try another cable or port. If that does not help, run `adb kill-server`.

**The cable was disconnected halfway through.** Reconnect it and click **Deshacer**. The change that was in progress is reverted too.

**An app disappeared and I want it back.** Use **Deshacer**, or run `adb shell pm enable --user 0 package.name`.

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

Issues and pull requests are welcome in English or Spanish. These documents are in Spanish for now:

- [CONTRIBUTING.md](CONTRIBUTING.md): how to contribute and add apps
- [docs/arquitectura.md](docs/arquitectura.md): how the code is organized
- [docs/catalogo.md](docs/catalogo.md): how the app catalog works
- [CHANGELOG.md](CHANGELOG.md): change history

To regenerate the screenshots, run `python packaging/capturas.py` (Windows only, requires `pillow`).

## Alternatives

[Universal Android Debloater NG](https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation) has a far larger catalog. If you only want to remove preinstalled apps, it is the better choice. Android Doctor focuses on diagnosing, explaining, and measuring.

## License

[MIT](LICENSE). Use it at your own risk.
