# Changelog

Based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Changed

- Uninstalling (`--uninstall`, or `uninstall_installed_apps` for AI agents) now also offers the apps you installed that are already disabled. Before, they had to be enabled again first.
- The selected tab no longer cuts off its text.
- Simpler window: the Optimize screen no longer asks for a profile or offers to measure. It always uses the balanced profile. Both options are still in the terminal (`--profile` and `--measure`).
- Examining the phone now takes 3 calls to adb instead of 17, and the app usage history is filtered on the phone, so only the lines that matter travel over USB. The results are the same.
- New window made with Qt (PySide6): a side menu with Home, Optimize, and Live monitor; a home screen that sums up storage, memory, battery, and security; charts in the live monitor; a progress ring; and a confirmation sheet. It follows the system's light or dark theme and keeps every function of the old window. Install it with `pip install "android-doctor[ventana]"`, which now brings `PySide6-Essentials` instead of CustomTkinter.

### Added

- Live monitor: battery level, temperature, and charging state, CPU, RAM in use, storage, network speed, the open app, and time since restart, updated every 2 seconds. In the window (**Live monitor** button), in the terminal (`android-doctor monitor`), and for AI agents (`live_stats`). It only reads, uses one light adb command per reading, waits if the cable comes loose, and leaves out what a phone does not report.
- General recommendations after the diagnosis, in the window, the terminal, and `examine_phone`: replace a faulty or worn battery (800+ cycles), let a hot phone cool down (42 °C), free up storage (85%+ full), use lighter apps (3 GB of RAM or less), be careful with banking after 2 years without security patches, and check for updates below Android 10. Each one appears only when the phone reports that data, and they always come with a note to see an expert if in doubt.
- `android-doctor mcp`: an MCP server so AI agents like Claude Code and Codex can examine the phone, suggest changes, apply the ones you approve, and undo them. Every change takes two steps: a plan with a confirmation code, then the change. Install it with `pip install "android-doctor[mcp]"`. See [AI agents](docs/agents.md).

## [0.1.0] - 2026-12-31

First experimental version.

### Added

- English and Spanish, with a language menu, `--lang`, and one file per language.
- Commands `diagnose`, `optimize`, `undo`, `history`, and `window`. The Spanish names still work.
- Window with light, dark, and automatic themes, step-by-step progress, and a clear final screen.
- Profiles `balanced`, `lean`, and `senior`.
- Scripts to apply and undo without the tool.
- Optional before and after measurements.
