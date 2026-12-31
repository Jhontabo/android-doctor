# Contributing

[Español](docs/es/colaborar.md)

Issues and pull requests are welcome in English or Spanish.

## Ways to help

- **Add a language:** one file, no programming. See [docs/translating.md](docs/translating.md).
- **Try it on your phone** and tell us how it went in an issue.
- **Add an app to the catalog**, as explained below.
- **Fix or improve the code.**

## Set up

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux and macOS: source .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check .
```

The tests do not need a phone.

## Send a pull request

1. Fork the repository and create a branch.
2. Make your change and run `pytest` and `ruff check .`.
3. Open the pull request and explain what changes and how you tested it.

## Add an app to the catalog

1. Disable it: `adb shell pm disable-user --user 0 the.package`
2. Restart, and try calls, messages, camera, Wi-Fi, and keyboard.
3. Enable it and check that it comes back: `adb shell pm enable --user 0 the.package`
4. Add it as described in [docs/catalog.md](docs/catalog.md), and state the phone model and Android version in the pull request.

## Code changes

- Every new change to the phone must have an `undo`, or ask for a separate confirmation.
- Add a test. If you touch `session.py`, check both applying and undoing.
- If you propose an optimization, include before and after measurements.
- Write user-facing texts in plain English inside `t("...")`, and add the Spanish version.

## Website

The [website](https://jhontabo.github.io/android-doctor/) lives in `site/`, with one text file per language in `site/texts/`. To see it on your computer:

```sh
python site/build.py
python -m http.server --directory _site
```

It is published automatically when a change reaches `main`. Its download button uses the version in `src/android_doctor/__init__.py`, so publish that release first.

## Privacy

Do not publish serial numbers, accounts, personal screenshots, or the `~/.android-doctor` folder.
