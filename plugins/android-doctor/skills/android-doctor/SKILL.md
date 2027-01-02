---
name: android-doctor
description: Diagnose and lighten an Android phone connected by USB with Android Doctor, and undo its changes. Use when the person wants to speed up, clean up or debloat an Android phone, asks why their phone is slow or full, wants to remove or disable preinstalled apps, or wants to undo changes Android Doctor made. Do not use for Android app development or for phones that aren't connected to this computer.
---

# Android Doctor

Android Doctor examines an Android phone over adb, without root, suggests what to turn off, applies only what the person approves, and saves how to undo every change. You use it through its MCP tools: `list_phones`, `examine_phone`, `live_stats`, `propose_changes`, `apply_changes`, `undo_changes` and `list_sessions`.

## Before you start

- If the tools aren't available, tell the person how to connect the server and stop: `pip install "android-doctor[mcp] @ git+https://github.com/Jhontabo/android-doctor"`, then `claude mcp add --scope user android-doctor -- android-doctor mcp` (Claude Code) or `codex mcp add android-doctor -- android-doctor mcp` (Codex). It also needs `adb` from the Android platform-tools.
- If `list_phones` shows no phone or an `unauthorized` one, explain the fix in plain words: data cable, phone unlocked, USB debugging on, accept the "Allow USB debugging?" prompt. If there are several, ask which one and pass its `serial`.

## The flow

1. **Examine.** Call `examine_phone` and explain the findings in a few plain sentences: storage, RAM, battery, security patches. It changes nothing. If it returns `recommendations`, share them as general advice, not a diagnosis, together with `recommendations_note`: an expert should check the phone if in doubt.
2. **Propose.** Call `propose_changes` (profile `balanced` unless the person wants `lean` or `senior`). Group the changes for the person: preinstalled apps, their own apps, settings. Say what each does, which are preselected, and which can't be undone. Mention the notes, such as an app that handles money or one used today.
3. **Let them choose.** The person decides. Never add a change they didn't choose, and never choose their own apps for them.
4. **Show the plan.** Call `apply_changes` with the chosen `change_ids` and no `confirmation`. It changes nothing and returns `would_do` and a `confirmation` code. Show that list, plus `cannot_be_undone` and `data_loss` if present.
5. **Apply only after a clear yes.** Call `apply_changes` again with the same arguments and that code. Then report what was done, what failed, the session name, and suggest restarting the phone.
6. **Undo when asked.** `undo_changes` works the same way: first without `confirmation` to show what it would revert, then with the code after the person says yes.

## Live values

When the person asks how the phone is doing right now (battery, heat, CPU, memory, network, the open app), call `live_stats`. It only reads and returns one reading, leaving out anything the phone doesn't report. Call it a few times if they want to see how the values change, for example while an app is open. For a screen that updates by itself, suggest `android-doctor monitor` in a terminal, or the Live monitor button in the window.

## Rules

- Never pass a `confirmation` code the person hasn't approved in this conversation, and never reuse one from an earlier plan. If the tool says the code doesn't match, show the new plan and ask again.
- Only offer uninstalling (`uninstall_installed_apps`) if the person asks for it. It also covers their apps that are already disabled. It deletes the apps and their data forever.
- Don't change the phone any other way. No `adb shell pm`, `settings put` or similar commands of your own: changes made outside the tools aren't saved in a session and can't be undone with Android Doctor.
- Protected apps (Play Store, Google services, WhatsApp), the launcher and the keyboard are never offered. Don't try to work around that.
- If the connection drops while applying, say that some changes may be applied and offer `undo_changes`.
- Answer in the person's language. To get the tool messages in Spanish, the server can be started with `android-doctor --lang es mcp`.
