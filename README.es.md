# Android Doctor

[English](README.md) · **Español** · [Página web](https://jhontabo.github.io/android-doctor/es/)

Diagnostica un teléfono Android lento, te propone qué quitar, lo aplica y te deja **volver atrás**. Sin root.

![Inicio con el resumen del teléfono en modo oscuro](docs/screenshots/es/dark.png)

> **Versión experimental (0.1).** Mira [en qué teléfonos se ha probado](#teléfonos-probados) y haz copia de tus fotos antes de usarla.

Disponible en **español e inglés**. [Añade tu idioma](docs/es/traducir.md) con un solo archivo.

## Contenido

- [Qué hace](#qué-hace)
- [Pantallazos](#pantallazos)
- [Instalación](#instalación)
- [Preparar el teléfono](#preparar-el-teléfono)
- [Usar la ventana](#usar-la-ventana)
- [Usar la terminal](#usar-la-terminal)
- [Usarlo con agentes de IA](#usarlo-con-agentes-de-ia)
- [Perfiles](#perfiles)
- [Idiomas](#idiomas)
- [Seguridad](#seguridad)
- [Problemas frecuentes](#problemas-frecuentes)
- [Teléfonos probados](#teléfonos-probados)
- [Desarrollo](#desarrollo)

## Qué hace

1. **Diagnostica:** almacenamiento, RAM, batería, parches de seguridad y qué ocupa la memoria.
   También da **recomendaciones generales**, como cambiar una batería muy usada o liberar espacio. Son solo una guía: si tienes dudas, lo mejor es llevar el teléfono a una persona experta.
2. **Propone:** apps de fábrica prescindibles, apps que casi no usas y ajustes. Explica el efecto de cada cambio.
3. **Tú eliges:** nada se cambia sin tu confirmación.
4. **Lo aplica:** antes de tocar nada, guarda cómo deshacerlo. Ves en qué paso va y cuándo terminó.
5. **Mide, si quieres:** en la terminal, con `--medir`, compara antes y después, y avisa si algo empeoró.
6. **Muestra valores en vivo:** el monitor actualiza cada 2 segundos la batería, la temperatura, la CPU, la RAM, el almacenamiento, la red y la app abierta. Solo lee.

## Pantallazos

Hechos con un teléfono simulado.

| Cambios sugeridos | Confirmación |
|---|---|
| ![Lista de cambios sugeridos](docs/screenshots/es/optimize.png) | ![Confirmación antes de aplicar](docs/screenshots/es/confirm.png) |

| Progreso paso a paso | Pantalla final |
|---|---|
| ![Progreso con porcentaje](docs/screenshots/es/progress.png) | ![Aviso de que terminó](docs/screenshots/es/done.png) |

| Monitor en vivo | Modo claro |
|---|---|
| ![Monitor en vivo con gráficas](docs/screenshots/es/monitor.png) | ![Inicio en modo claro](docs/screenshots/es/light.png) |

## Instalación

### Windows, sin Python

Descarga `AndroidDoctor.exe` desde la [página de versiones](https://github.com/Jhontabo/android-doctor/releases). También necesitas `adb`, de las [platform-tools de Android](https://developer.android.com/tools/releases/platform-tools), en tu `PATH`.

El archivo no está firmado, así que Windows puede mostrar un aviso la primera vez.

### Con Python

Necesitas `adb`, que viene en las [platform-tools de Android](https://developer.android.com/tools/releases/platform-tools), y Python 3.10 o posterior.

Descarga el proyecto y, desde su carpeta:

```sh
pip install ".[ventana]"   # ventana y terminal
pip install .              # solo terminal, sin dependencias
```

### Crear un `.exe` para Windows

Quien lo use no necesita Python, pero sí `adb`.

```sh
pip install ".[ventana]" pyinstaller
pyinstaller --onefile --windowed --name AndroidDoctor --collect-data android_doctor packaging/window.py
```

Queda en `dist/AndroidDoctor.exe`. Como no está firmado, Windows puede mostrar un aviso la primera vez.

## Preparar el teléfono

1. En **Ajustes > Acerca del teléfono**, toca 7 veces **Número de compilación** (en Xiaomi, **Versión del SO**).
2. En **Opciones para desarrolladores**, activa **Depuración por USB**.
3. Conéctalo por USB, desbloquéalo y acepta el aviso.

Al terminar, apaga la depuración por USB.

## Usar la ventana

```sh
android-doctor ventana
```

1. Pulsa **Examinar teléfono**. Solo lee.
2. Revisa las pestañas **De fábrica**, **Tus apps** y **Ajustes**. Algunas opciones ya vienen marcadas.
3. Pulsa **Aplicar**, revisa la lista y confirma.
4. Espera a la pantalla **Listo** antes de desconectar el cable.

**Deshacer** revierte la última sesión de ese teléfono. **Monitor en vivo** muestra los valores del teléfono mientras cambian, y **Detener monitor** vuelve. Arriba eliges el idioma y el tema claro, oscuro o automático.

## Usar la terminal

| Comando | Qué hace |
|---|---|
| `android-doctor diagnosticar` | Examina sin cambiar nada |
| `android-doctor optimizar` | Eliges, confirmas y aplica |
| `android-doctor deshacer [sesión]` | Revierte la última sesión, o la que indiques |
| `android-doctor historial` | Lista las sesiones guardadas |
| `android-doctor monitorear` | Muestra en vivo la batería, la temperatura, la CPU, la RAM, el almacenamiento, la red y la app abierta. Solo lee |
| `android-doctor ventana` | Abre la interfaz gráfica |

Los comandos también existen en inglés: `diagnose`, `optimize`, `undo`, `history`, `monitor` y `window`.

`monitorear` se actualiza cada 2 segundos hasta que pulses Ctrl+C. Cámbialo con `--intervalo` (segundos, mínimo 1), o detenlo tras unas lecturas con `--lecturas`. Si se suelta el cable, espera a que el teléfono vuelva. Los datos que un teléfono no da no se muestran.

Opciones de `optimizar`:

| Opción | Efecto |
|---|---|
| `--perfil` | `equilibrado`, `ligero` o `mayor` |
| `--medir` | Compara el rendimiento antes y después |
| `--solo-guion` | Crea los guiones sin ejecutarlos |
| `--desinstalar` | Desinstala tus apps en vez de desactivarlas, incluidas las ya desactivadas. **Borra sus datos** |

Con varios teléfonos conectados, añade `--serial`. Si el comando no aparece, usa `python -m android_doctor`.

## Usarlo con agentes de IA

Claude Code, Codex y otros agentes pueden usar Android Doctor con su servidor MCP: le pides en palabras normales, el agente examina el teléfono, sugiere cambios y aplica **solo lo que tú apruebes**. Cada cambio va en dos pasos, un plan con un código de confirmación y luego el cambio, y queda guardado para poder deshacerlo.

**Plugin de Claude Code** (servidor y skill juntos). Necesita [uv](https://docs.astral.sh/uv/) y `adb`. Dentro de Claude Code, escribe:

```text
/plugin install android-doctor --marketplace Jhontabo/android-doctor
```

En versiones anteriores a la 2.1.275, usa `/plugin marketplace add Jhontabo/android-doctor` y luego `/plugin install android-doctor@android-doctor`.

**Cualquier agente, con pip:**

```sh
pip install "android-doctor[mcp] @ git+https://github.com/Jhontabo/android-doctor"
claude mcp add --scope user android-doctor -- android-doctor --lang es mcp   # Claude Code
codex mcp add android-doctor -- android-doctor --lang es mcp                 # Codex
```

El skill en [`plugins/android-doctor/skills/android-doctor`](plugins/android-doctor/skills/android-doctor/SKILL.md) le enseña al agente el flujo seguro. Sin el plugin, copia esa carpeta a `~/.claude/skills/` para Claude Code, o a `~/.agents/skills/` para Codex.

Luego prueba: *"Examina mi teléfono y dime qué puedo quitar."* En [Agentes de IA](docs/es/agentes.md) están las herramientas y cómo se mantiene seguro.

## Perfiles

La ventana usa siempre **Equilibrado**, para que sea más sencilla. En la terminal puedes elegir otro con `--perfil`.

| Perfil | Para quién |
|---|---|
| **Equilibrado** | Quita lo que casi nadie usa |
| **Ligero** | Además marca lo opcional que lleva tiempo sin abrirse |
| **Mayor** | Como equilibrado, con letra e iconos más grandes |

## Idiomas

El programa usa el idioma de tu sistema si está disponible y, si no, inglés. Cámbialo en el menú de arriba de la ventana, o con `--lang` en la terminal:

```sh
android-doctor --lang es diagnosticar
```

¿Quieres otro idioma? No hace falta programar: copias un archivo, lo traduces y abres un pull request. Mira [docs/es/traducir.md](docs/es/traducir.md).

## Seguridad

- **Desactiva en vez de desinstalar.** Los datos de la app se conservan.
- No ofrece el teclado, el launcher, el teléfono, los SMS ni otras piezas que estés usando.
- Las apps de bancos que reconoce llevan un aviso y nunca vienen marcadas.
- No toca fotos, chats, contactos ni cuentas.
- No se conecta a internet ni envía datos.
- Las sesiones quedan en `~/.android-doctor`, con guiones para deshacer sin la herramienta. Incluyen el número de serie: no las publiques.

Más detalles en [docs/es/seguridad.md](docs/es/seguridad.md).

## Problemas frecuentes

**No encuentra el teléfono.** Desbloquéalo y acepta el aviso de depuración. Si ya estaba activa, apágala y enciéndela, y prueba otro cable o puerto. Si sigue igual, ejecuta `adb kill-server`.

**Se cortó el cable a mitad.** Reconecta y pulsa **Deshacer**. El cambio que quedó a medias también se revierte.

**Una app desapareció y la quiero de vuelta.** Usa **Deshacer**, o `adb shell pm enable --user 0 nombre.del.paquete`.

**Algunas apps salen con un código como `com.empresa.app`.** Android no entrega el nombre visible por `adb`. Solo se traducen las más comunes.

**¿Por qué no precompila las apps ni limita las que quedan en memoria?** Lo medimos en un Moto G8 Play y no compensó: WhatsApp abrió un 31 % más lento, y el límite liberó unos 30 MB a cambio de cerrar apps en uso.

## Teléfonos probados

| Teléfono | Diagnóstico | Aplicar | Deshacer |
|---|---|---|---|
| Xiaomi Redmi Note 12 Pro, Android 13 | Sí | Sí, 10 cambios | Pendiente |
| Moto G8 Play, Android 10 | Pendiente | Pendiente | Pendiente |

Las técnicas y el catálogo vienen de optimizar a mano ese Moto G8 Play. Aplicar y deshacer se prueban además con un teléfono simulado.

## Desarrollo

```sh
pip install -e ".[dev]"
pytest
ruff check .
```

- [docs/es/colaborar.md](docs/es/colaborar.md): cómo colaborar y añadir apps
- [docs/es/traducir.md](docs/es/traducir.md): cómo añadir un idioma
- [docs/es/arquitectura.md](docs/es/arquitectura.md): cómo está organizado
- [docs/es/catalogo.md](docs/es/catalogo.md): cómo funciona el catálogo
- [CHANGELOG.md](CHANGELOG.md): historial de cambios, en inglés

Los pantallazos se regeneran con `python packaging/screenshots.py` (Windows, requiere `pillow`).

## Alternativas

[Universal Android Debloater NG](https://github.com/Universal-Debloater-Alliance/universal-android-debloater-next-generation) tiene un catálogo muchísimo mayor. Si solo quieres quitar apps de fábrica, es mejor opción. Android Doctor se centra en diagnosticar, explicar y medir.

## Licencia

[MIT](LICENSE). Úsalo bajo tu responsabilidad.
