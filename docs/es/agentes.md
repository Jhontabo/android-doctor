# Usar Android Doctor desde un agente de IA

[English](../agents.md)

Android Doctor trae un servidor [MCP](https://modelcontextprotocol.io), para que agentes como **Claude Code** y **Codex** examinen un teléfono, sugieran cambios, apliquen los que tú apruebes y los deshagan. Es el mismo motor de la ventana y la terminal, con las mismas reglas.

## Instalar

Necesitas Python 3.10 o superior y `adb`, igual que para la [terminal](../../README.es.md#instalación). El servidor usa el SDK oficial de MCP, que es un extra opcional:

```sh
pip install "android-doctor[mcp] @ git+https://github.com/Jhontabo/android-doctor"
```

Desde una copia del repositorio, `pip install ".[mcp]"` hace lo mismo. Compruébalo con `android-doctor mcp --help`.

## Conectarlo

**Claude Code**

```sh
claude mcp add --scope user android-doctor -- android-doctor --lang es mcp
```

**Codex**

```sh
codex mcp add android-doctor -- android-doctor --lang es mcp
```

O agrega esto a `~/.codex/config.toml`:

```toml
[mcp_servers.android-doctor]
command = "android-doctor"
args = ["--lang", "es", "mcp"]
```

Cualquier otro cliente MCP funciona igual: el comando es `android-doctor mcp`, por la entrada y salida estándar. `--lang es` hace que los mensajes salgan en español.

Conecta el teléfono con la depuración por USB activada, como en [Preparar el teléfono](../../README.es.md#preparar-el-teléfono), y pídele al agente algo como *"Examina mi teléfono y dime qué puedo quitar"*.

## Herramientas

| Herramienta | Qué hace | ¿Cambia el teléfono? |
|---|---|---|
| `list_phones` | Muestra los teléfonos que ve adb | No |
| `examine_phone` | Almacenamiento, RAM, batería, parche de seguridad, problemas y recomendaciones generales | No |
| `live_stats` | Una lectura en vivo: batería, temperatura, carga, CPU, RAM, almacenamiento, velocidad de red y app abierta | No |
| `propose_changes` | Qué se puede cambiar, con un id, su efecto y si se puede deshacer | No |
| `apply_changes` | Aplica los cambios elegidos, en dos pasos | Solo en el segundo paso |
| `undo_changes` | Revierte una sesión guardada, en dos pasos | Solo en el segundo paso |
| `list_sessions` | Sesiones guardadas en esta computadora | No |

## Cómo se mantiene seguro

- **Dos pasos para todo cambio.** Sin un código de confirmación, `apply_changes` y `undo_changes` no cambian nada: devuelven el plan exacto y un código. El agente tiene que mostrarte el plan y volver a llamar con ese código. El código solo sirve para ese plan, en ese teléfono y ese día. Si el teléfono o la lista cambian, no se aplica nada y se muestra un plan nuevo.
- **Solo lo que propone el motor.** Las apps protegidas (Play Store, servicios de Google, WhatsApp), el launcher, el teclado y otras apps en uso nunca se ofrecen, así que un agente tampoco puede cambiarlas.
- **Primero se guarda cómo deshacer.** Cada cambio se escribe en una sesión en el disco antes de tocar el teléfono, como en la ventana. Puedes deshacerlo desde el agente, desde la ventana o con `android-doctor deshacer`.
- **Desinstalar hay que pedirlo.** Solo se ofrece con `uninstall_installed_apps` activado, y el plan avisa que se pierden los datos. También incluye las apps de la persona que ya están desactivadas.

Tu agente también te pregunta antes de usar cada herramienta, salvo que se lo hayas permitido. **Deja esa pregunta activa para `apply_changes` y `undo_changes`**, para aprobar tú cada cambio.
