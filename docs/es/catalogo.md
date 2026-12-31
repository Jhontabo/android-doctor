# Catálogo de apps

[English](../catalog.md)

Está en `src/android_doctor/data/catalog.json`. Cada entrada tiene:

| Campo | Significado |
|---|---|
| `id` | Nombre del paquete |
| `name` | Nombre comprensible, en inglés |
| `level` | `recommended`, `optional` o `manual` |
| `impact` | Qué deja de funcionar, en inglés sencillo |
| `tested` | `true` solo si alguien la desactivó en un teléfono real, reinició y comprobó que todo iba bien |

- **`recommended`** viene marcada, salvo que se haya usado en los últimos 30 días.
- **`optional`** solo se marca en el perfil `lean` (ligero) y si no se usa.
- **`manual`** nunca se marca, porque trabaja sin abrirla: avisos, respaldos o llamadas.

Una entrada con `tested: false` nunca se marca y no puede ser `recommended`.

Añade el español de `name` e `impact` en `src/android_doctor/locales/es.json`.

No copies listas de otros proyectos sin revisar su licencia. Universal Android Debloater, por ejemplo, usa GPL-3.0.
