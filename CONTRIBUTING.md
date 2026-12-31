# Cómo colaborar

## Preparar el entorno

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux y macOS: source .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check .
```

Las pruebas no necesitan un teléfono.

## Añadir una app al catálogo

1. Desactívala: `adb shell pm disable-user --user 0 el.paquete`
2. Reinicia y prueba llamadas, mensajes, cámara, Wi-Fi y teclado.
3. Reactívala y comprueba que vuelve: `adb shell pm enable --user 0 el.paquete`
4. Añádela siguiendo [docs/catalogo.md](docs/catalogo.md) e indica modelo y versión de Android en el pull request.

## Cambios en el código

- Todo cambio nuevo en el teléfono debe tener `undo`, o pedir una confirmación aparte.
- Añade una prueba. Si toca `session.py`, comprueba aplicar y deshacer.
- Si propones una optimización, acompáñala de mediciones de antes y después.
- Los textos van en español sencillo, sin tecnicismos.

## Privacidad

No publiques números de serie, cuentas, capturas personales ni la carpeta `~/.android-doctor`.
