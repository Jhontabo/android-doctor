# Changelog

Based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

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
