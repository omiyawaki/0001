# Project 0001 - Agent Notes

This project measures and logs laps around the Albany Greenway loop. The root
`/Users/miyawaki/Documents/Projects/AGENTS.md` instructions still apply.

## Non-Intrusive App Testing

Osamu often uses the machine while Codex is testing. Prefer testing methods
that do not steal keyboard or window focus.

- Use non-interactive checks first: `swift test`, `swift build`, JSON/data
  validation scripts, import dry runs, signing checks, and static inspection.
- For visual QA, prefer offscreen or generated snapshots written under
  `build/visual-qa/` instead of launching and activating the installed app.
- If the actual macOS app must be launched, try background-safe launch methods
  such as `open -gj ~/Applications/Laps.app` and avoid AppleScript `activate`.
- Do not use focus-stealing UI automation, clicks, typing, or foreground app
  activation unless the user explicitly asks for it or grants permission in the
  current turn.
- If foreground interaction is the only reliable way to verify a behavior,
  explain why and ask before taking over the window.

## Run Log Git Sync

The Laps app keeps official run data in
`data/app/greenway-lap-log/runs.json`. Whenever app code or import scripts add,
edit, or delete run-log data, stage and commit only that run-log file. Push the
commit only when the project repo has an upstream or an `origin` remote already
configured.

Do not auto-stage broad project changes as part of a data commit; source,
documentation, geometry, and generated-file changes should remain separate.
The current app-side sync can be disabled for special local runs with
`LAPS_DISABLE_GIT_SYNC=1`.
