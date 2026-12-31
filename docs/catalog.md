# App catalog

[Español](es/catalogo.md)

It lives in `src/android_doctor/data/catalog.json`. Each entry has:

| Field | Meaning |
|---|---|
| `id` | Package name |
| `name` | Readable name, in English |
| `level` | `recommended`, `optional`, or `manual` |
| `impact` | What stops working, in plain English |
| `tested` | `true` only if someone disabled it on a real phone, restarted, and checked that everything worked |

- **`recommended`** is preselected, unless it was used in the last 30 days.
- **`optional`** is only selected in the `lean` profile, and only if unused.
- **`manual`** is never selected, because it works without being opened: notifications, backups, or calls.

An entry with `tested: false` is never preselected and cannot be `recommended`.

Add the Spanish version of `name` and `impact` to `src/android_doctor/locales/es.json`. See [translating.md](translating.md).

Do not copy lists from other projects without checking their license. Universal Android Debloater, for example, uses GPL-3.0.
