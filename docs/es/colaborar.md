# Cómo colaborar

[English](../../CONTRIBUTING.md)

## Preparar el entorno

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux y macOS: source .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check .
```

Las pruebas no necesitan un teléfono.

## Añadir un idioma

Es un solo archivo y no hace falta programar. Mira [traducir.md](traducir.md).

## Añadir una app al catálogo

1. Desactívala: `adb shell pm disable-user --user 0 el.paquete`
2. Reinicia y prueba llamadas, mensajes, cámara, Wi-Fi y teclado.
3. Reactívala y comprueba que vuelve: `adb shell pm enable --user 0 el.paquete`
4. Añádela siguiendo [docs/es/catalogo.md](catalogo.md) e indica modelo y versión de Android en el pull request.

## Cambios en el código

- Todo cambio nuevo en el teléfono debe tener `undo`, o pedir una confirmación aparte.
- Añade una prueba. Si toca `session.py`, comprueba aplicar y deshacer.
- Si propones una optimización, acompáñala de mediciones de antes y después.
- Los textos van en inglés sencillo dentro de `t("...")`, con su versión en español. Mira [traducir.md](traducir.md).

## Página web

La [página](https://jhontabo.github.io/android-doctor/es/) está en `site/`, con un archivo de textos por idioma en `site/texts/`. Para verla en tu computador:

```sh
python site/build.py
python -m http.server --directory _site
```

Se publica sola cuando un cambio llega a `main`. El botón de descarga usa la versión de `src/android_doctor/__init__.py`, así que publica primero esa versión.

## Privacidad

No publiques números de serie, cuentas, capturas personales ni la carpeta `~/.android-doctor`.
