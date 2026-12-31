# Seguridad y reversibilidad

[English](../safety.md)

## Qué se puede deshacer

| Cambio | ¿Reversible? | Cómo |
|---|---|---|
| Desactivar una app | Sí | Se vuelve a activar, con sus datos |
| Animaciones, letra, tamaño | Sí | Se restaura el valor anterior exacto |
| Limitar en segundo plano | Sí | Se restaura el modo anterior |
| Vaciar la caché | No hace falta | Las apps la crean de nuevo |
| Desinstalar (`--desinstalar`) | **No** | Hay que reinstalar y se pierden los datos |

## Si algo falla

- **Se cortó el cable:** reconecta y ejecuta `android-doctor deshacer`. El cambio que quedó a medias también se revierte.
- **El teléfono no respondió a tiempo:** ese cambio pudo aplicarse igual, así que `android-doctor deshacer` también lo revierte.
- **No tienes la herramienta a mano:** ejecuta `undo.ps1` o `undo.sh`, en `~/.android-doctor/sesiones/<sesión>/`. Solo necesitan `adb`.
- **Activar una sola app:** `adb shell pm enable --user 0 nombre.del.paquete`

## Reglas del proyecto

1. Se guarda cómo deshacer **antes** de aplicar.
2. `diagnosticar` nunca modifica el teléfono.
3. Nada irreversible sin una confirmación aparte.
4. Un paquete desconocido del sistema no se ofrece.
5. No se tocan cuentas, protección contra robo ni contenido personal.

## Por qué no borra datos de apps

`pm clear` elimina también lo que la app guardó en la tarjeta SD, algo fácil de pasar por alto. Por eso no se usa.
