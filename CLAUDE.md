# Project 0001 - Agent Notes

This project measures and logs laps around the Albany Greenway loop. The root
`/Users/miyawaki/Documents/Projects/AGENTS.md` instructions still apply.

## Native App

`apps/Laps/` is a native macOS SwiftUI app deployed to
`~/Applications/Laps.app`.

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

# Local macOS app building

Use this policy for local native macOS apps built outside the App Store.

## Architecture map

- Read `AppleAppBlueprint.yaml` and `APPLE_APP_MAP.md` before changing app
  structure, build scripts, icon tooling, update behavior, or shared visual
  controls.
- Treat `AppleAppBlueprint.yaml` as the machine-readable source of truth for
  imported universal components, package dependencies, app-local modules,
  deploy commands, and source fingerprint inputs.
- Treat `APPLE_APP_MAP.md` as generated documentation. Regenerate it from the
  blueprint instead of hand-editing it.

## Shared toolkit

- Reusable Apple app code and tooling belongs in `~/tools/apple-app-tools`.
- Runtime UI and update behavior should be imported through SwiftPM products
  such as `AppleAppDesignSystem` and `LocalAppUpdateKit`, not copied into app
  source.
- Packaging should go through `apple-app-tools mac package` so local apps write
  consistent `LocalAppBuild.json` metadata for update detection.
- Icon Composer asset builds should use the `IconComposerBuild` tool in
  `apple-app-tools`; the older `~/tools/icon-composer-build` repo is only a
  compatibility wrapper.

## Native macOS design default

- Design local macOS apps to look and behave like first-party macOS apps by
  default. Start with standard SwiftUI or AppKit structures, placements,
  controls, and toolbar items before adding custom drawing or layout.
- For Liquid Glass, prefer system-provided glass button styles, toolbar
  grouping, materials, and control sizing. Do not simulate glass with custom
  backgrounds, fixed frames, ad hoc capsules, or plain icon buttons.
- If a toolbar item looks unlike a standard Apple toolbar control, treat that
  as a design bug. Fix the shared component or design-system primitive rather
  than tuning the app around it.
- Use color only when it carries meaning, such as update availability, warning,
  or primary action state. Keep the control shape, padding, hit target, hover
  behavior, and disabled state native.
- Grep the active SDK's swiftinterface or headers to confirm what a candidate
  API renders before you swap frameworks or button styles. A "still wrong"
  visual usually means the right API with the wrong shape, control size, tint,
  or placement. Jumping frameworks rarely fixes a tuning problem.
- If you have iterated on the same shared control twice without user approval
  of the visual result, stop. Re-ground in Apple docs and SDK headers, and
  capture a before-and-after screenshot pair before changing the API again.
- Verify visual changes with before-and-after screenshots of the actual
  installed app under `build/visual-qa/`. SwiftUI previews do not render the
  deployed toolbar chrome. To surface the update toolbar button for QA, add
  a one-line probe to a source file under the blueprint fingerprint scope
  and remove it after capturing.
- Do not write tests that assert the literal source-string shape of a UI
  implementation under iteration. A test like
  `source.contains(".buttonStyle(.glass)")` gets rewritten to match each new
  attempt and stops signaling regressions. Encode a user-visible invariant
  instead, or skip unit tests for visual code and rely on screenshot QA.
- When replacing a previous shared-control implementation, the commit message
  must say why the prior approach looked wrong, so a falsified hypothesis does
  not get re-tried later.

## Update UI

- Local macOS apps that declare `local-update-ui` must expose the shared update
  affordance with `LocalAppUpdateToolbarButton` in the trailing toolbar.
- The button is hidden when the installed app fingerprint matches source. It
  appears only when a local update is available, then redeploys and reopens the
  installed app.
- `LocalAppUpdateToolbarButton` should use the native Liquid Glass toolbar
  button pattern: system button styling, system sizing, an icon-only label, and
  no app-local custom chrome.
- Do not build a second app-local updater or update button. Extend
  `LocalAppUpdateKit`, `AppleAppDesignSystem`, or the blueprint registry in
  `apple-app-tools` when the shared behavior needs to change.

# Apple app icon design

Use this policy whenever creating or revising an app icon for a native Apple
platform app, including macOS, iOS, iPadOS, watchOS, and Apple-platform variants
of cross-platform apps.

## Authoritative references

- Start from Apple's Human Interface Guidelines for app icons.
- Use Apple's current app icon production templates from Apple Design Resources
  for the grid, enclosure shape, and canvas.
- For iOS, iPadOS, macOS, and watchOS, prefer Icon Composer as the source of
  truth for modern icons. Keep the `.icon` document and layer source files in
  the repo when the app build system can support them.
- Treat flattened PNG and `.icns` files as exports or compatibility artifacts,
  not as the design source of truth.

## Design target

- Build around one large, unmistakable symbol or object that expresses the app's
  purpose. It must read at Dock/Finder sizes, not only at 1024 px.
- Prefer a simple background that supports the main object. For simple color or
  gradient fields, use the Icon Composer canvas fill instead of importing a
  full-canvas background artwork layer. Do not fill the canvas with unrelated
  decoration.
- Use a small number of curated shapes with intentional geometry, material,
  texture, lighting, and shadow. Avoid clip-art silhouettes, polygonal blobs,
  and tiny symbolic details that only make sense after explanation.
- Keep the core visual features consistent across default, dark, clear, and
  tinted appearances so the app remains recognizable when the system appearance
  changes.
- Avoid text unless it is essential to the brand. App names, commands, and
  labels usually become clutter and do not localize or scale.

## Layer and material rules

- Provide square, unmasked 1024x1024 px layers for iOS, iPadOS, and macOS; let
  the system apply the final rounded-rectangle mask.
- Do not pre-mask layer corners. Predefined masks can interfere with system
  highlights and produce jagged edges.
- Use the Icon Composer canvas fill for plain backgrounds. Prefer the system
  fills, such as System Light and System Dark behavior, so default, dark, clear,
  and tinted renditions inherit the platform background treatment. A background
  artwork layer is appropriate only when it contains meaningful image content,
  material texture, or object detail that cannot be expressed as a canvas fill.
- Use foreground layers for the primary object and supporting details. Group
  layers only when the visual effect should apply to the group as a unit.
- Let Icon Composer and the system handle dynamic Liquid Glass effects such as
  specular highlights, blur, translucency, and many shadows. Do not bake static
  versions of these effects into flattened artwork unless there is a specific,
  tested reason.
- Do not create unrelated `dark.png` or `tinted.png` icons by hand. Variant
  appearances should be annotations or variants in the layered source, with
  flattened images exported only for preview, marketing, or older build paths.
  Avoid separate dark or tinted full-canvas background artwork when a system
  Icon Composer fill can provide the appearance change.

## Workflow

1. Review Apple's current app icon guidance and templates before drawing.
2. Make or gather a contact sheet of native Apple app icons that are adjacent in
   category, platform, or visual metaphor. Study silhouette, scale, material,
   edge treatment, shadows, and small-size readability.
3. Sketch the app metaphor as a single primary object. Reject concepts that need
   explanatory copy or several small props to make sense.
4. Build the source artwork as layered vectors or high-resolution rasters, then
   import foreground layers into Icon Composer when available. Remove simple
   background colors and gradients from exported artwork before import.
5. Set the background with the Icon Composer canvas fill. Use system fills for
   simple backgrounds unless the app identity requires a custom fill.
6. Preview default, dark, clear, and tinted appearances in Icon Composer against
   light and dark backgrounds. Rotate lighting and check multiple sizes.
7. Export compatibility assets from the layered source only after the design
   passes small-size review.
8. Install the icon in the app bundle and inspect it in Finder, Dock, Spotlight,
   and any in-app about/settings surfaces where it appears.

## Quality gate

Before accepting an icon, create a review sheet containing at least 1024, 512,
256, 128, 64, and 32 px previews on light and dark backgrounds. Compare the
sheet against current Apple system icons. The icon is not ready if the primary
object is ambiguous, the silhouette collapses, the colors only work in one
appearance, simple backgrounds are baked into imported artwork instead of the
Icon Composer fill, or the craft looks like generic generated clip art.

When Xcode's Icon Composer CLI is available, use `ictool` for repeatable
exports:

```bash
"/Applications/Xcode.app/Contents/Applications/Icon Composer.app/Contents/Executables/ictool" \
  AppIcon.icon \
  --export-image \
  --output-file /tmp/AppIcon-64.png \
  --platform macOS \
  --rendition Default \
  --width 64 \
  --height 64 \
  --scale 1
```

Run `ictool --help` on the local machine for the exact platform and rendition
names supported by the installed Xcode/Icon Composer version.
