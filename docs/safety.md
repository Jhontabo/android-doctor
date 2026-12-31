# Safety and undoing changes

[Español](es/seguridad.md)

## What can be undone

| Change | Reversible? | How |
|---|---|---|
| Disabling an app | Yes | It is enabled again, with its data |
| Animations, text, size | Yes | The exact previous value is restored |
| Background limits | Yes | The previous mode is restored |
| Clearing caches | Not needed | Apps create them again |
| Uninstalling (`--uninstall`) | **No** | You must reinstall, and the data is lost |

## If something goes wrong

- **The cable was disconnected:** reconnect it and run `android-doctor undo`. The change in progress is reverted too.
- **The phone did not answer in time:** that change may have been applied anyway, so `android-doctor undo` reverts it too.
- **You don't have the tool at hand:** run `undo.ps1` or `undo.sh`, in `~/.android-doctor/sesiones/<session>/`. They only need `adb`.
- **To enable a single app:** `adb shell pm enable --user 0 package.name`

## Project rules

1. How to undo is saved **before** applying.
2. `diagnose` never modifies the phone.
3. Nothing irreversible without a separate confirmation.
4. Unknown system packages are not offered.
5. Accounts, theft protection, and personal content are not touched.

## Why it does not clear app data

`pm clear` also deletes what the app stored on the SD card, which is easy to overlook. That is why it is not used.
