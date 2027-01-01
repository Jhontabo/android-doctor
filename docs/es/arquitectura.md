# Arquitectura

[English](../architecture.md)

El motor y la terminal son Python puro, sin dependencias. La ventana usa [Qt para Python (PySide6)](https://doc.qt.io/qtforpython-6/), y el servidor para agentes de IA usa el [SDK oficial de MCP](https://github.com/modelcontextprotocol/python-sdk). Los dos son opcionales. Cada módulo tiene una sola tarea:

| Módulo | Tarea |
|---|---|
| `adb.py` | Habla con el teléfono y reintenta si se corta el cable |
| `parsers.py` | Interpreta la salida de Android. Funciones puras |
| `facts.py` | Recoge el estado. Solo lee |
| `diagnosis.py` | Convierte datos en hallazgos |
| `advice.py` | Recomendaciones generales, solo con datos que da el teléfono |
| `monitor.py` | Valores en vivo, un solo comando barato de adb por lectura. Solo lee |
| `catalog.py` | Apps conocidas y lo que nunca se toca |
| `plan.py` | Decide qué proponer. No ejecuta nada |
| `session.py` | Guarda, aplica y deshace |
| `measure.py` | Mide y decide si hubo mejora |
| `i18n.py`, `settings.py` | Idiomas y preferencias |
| `gui.py` | Ventana. Consulta el teléfono en otro hilo |
| `gui_style.py` | El aspecto de la ventana: colores, hoja de estilos e iconos |
| `ui.py`, `cli.py` | Terminal y comandos |
| `agent.py` | Los mismos pasos para agentes de IA, sin preguntas por teclado. Los cambios piden un código de confirmación |
| `mcp_server.py` | Publica `agent.py` como servidor MCP. Ver [Agentes de IA](agentes.md) |

## Decisiones

- **Los comandos deben poder repetirse**, porque se reintentan tras una desconexión.
- **Solo se trabaja con el usuario principal (`--user 0`).** El perfil de trabajo y las apps duales no se tocan.
- **Un dato que falta es `None`**, nunca un valor supuesto. Los formatos cambian entre marcas.
- **Se mide con la mediana** de varios arranques en frío, sin contar el primero. Menos de un 15 % se considera ruido.
- **La ventana no congela.** El teléfono se consulta en otro hilo, que solo le manda funciones a la ventana con una señal de Qt. Mientras trabaja se pausa la limpieza automática de memoria, porque Qt no permite liberar controles desde ese hilo.
- **Las pruebas usan un teléfono simulado** (`tests/conftest.py`) y bloquean cualquier programa real.
