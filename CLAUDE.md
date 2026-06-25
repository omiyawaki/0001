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

# GUI app testing policy

Use this policy for GUI apps, packaged desktop apps, mobile apps, browser apps,
and app-like tools with user-facing controls.

## Non-focus testing default

GUI verification should avoid stealing window focus by default. Prefer
mechanisms that target the app under test without depending on it being
frontmost:

- app introspection endpoints or in-process test probes
- accessibility queries addressed to a specific app, window, or element
- simulator, browser, or automation APIs that address the target directly
- app logs, unified logging, process state, metrics, and screenshots captured
  by window or process identity
- background-safe launch modes such as hidden, offscreen, or non-activating
  starts when the app supports them

Host-specific exception: the `home` and `work` machines are operated as
headless/automation-safe environments. On those machines, agents may freely use
Simulator, browser, Chrome, Computer Use, click coordinates, global keyboard
input, AppleScript activation, and other focus-dependent interaction when that
is the fastest reliable way to test or debug. The non-focus default still
applies on `main` unless Osamu explicitly relaxes it for that session.

Do not use click coordinates, global keyboard input, AppleScript activation, or
other focus-dependent actions when a non-focus path can verify the same
behavior. Focus-dependent tests are allowed only when focus is the behavior
under test, such as first-responder routing, keyboard shortcuts, text entry, or
menu validation. In those cases, isolate the focused step, say why focus is
required, and avoid running it in a way that can be contaminated by the user
using the same machine.

## Performance budgets

User-facing local operations need explicit performance goals and verification.
This includes buttons, sidebar or tab switches, local filtering, local loading,
dragging, resizing, scrolling, opening panels, rendering previews, and any other
interaction where the app owns the work.

Default targets:

- Simple local controls and selection changes should target under 50 ms.
- View switches, local list updates, cached loads, and other heavier local UI
  work should stay under 100 ms at p95 unless the project sets a tighter goal.
- Continuous interactions such as dragging, resizing, scrolling, and scrubbers
  should avoid visible jank. Move expensive rendering, layout, indexing, or
  network work out of the synchronous interaction path.
- Initial app or view loads should show useful local state immediately when a
  cache, local database, or persisted model exists.

If an operation misses its budget, profile before changing code. Identify
whether time is spent in app-owned work, framework layout, rendering, network
I/O, or test harness overhead, then fix the app-owned part first.

## Network and remote work

Waiting is acceptable when the operation depends on a system outside the app's
ownership, such as a third-party web page, package registry, or external API.
Even then, the local UI response should be immediate: show progress, keep the
app responsive, preserve cancellation or retry paths, and avoid blocking
navigation.

Inter-machine services that are part of Osamu's own workflow, including mesh
communication across `main`, `home`, and `work`, count as app-adjacent
infrastructure. Optimize, cache, batch, or make them local-first where possible
rather than treating their latency as an unavoidable external delay.

## Evidence before completion

Before claiming a GUI change is complete:

1. Run the relevant unit, integration, or UI tests.
2. Measure representative user-facing operations against their budget.
3. Use non-focus verification unless the behavior itself requires focus.
4. Report the measured before-and-after numbers when performance was part of
   the request.

Do not rely on a screenshot, manual click path, or passing helper function when
the visible app may still be using a different rendering or interaction path.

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
- Icon Composer asset builds should use the `apple-app-tools icon build`
  command, backed by the `IconComposerBuild` module in
  `~/tools/apple-app-tools`.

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

# Python environment policy

Use this policy for any project that runs Python on Osamu's local macOS
machines: `main`, `home`, and `work`. Python on NCAR Derecho has its own rules
at the bottom.

The goal is one shared, predictable Python setup across machines so envs
don't accumulate per project.

## Canonical layout

- A single mamba install via Homebrew `micromamba`, exposed as `mamba`.
- One env root prefix: `MAMBA_ROOT_PREFIX="$HOME/mamba"`. Never use
  micromamba's default `~/.local/share/mamba/envs/`. If you find envs
  there, rebuild them under `~/mamba/envs/` from an explicit spec.
- Two shared envs cover most work:
  - `scientific`: numpy, scipy, xarray, pandas, matplotlib, netcdf4, h5py,
    dask, pyproj, shapely, rasterio, scikit-image, laspy, pillow, ipython.
    Python 3.14. For geospatial and numerical work.
  - `tools`: textual, typer, ruamel.yaml, httpx, networkx, pybtex, libtmux,
    pyvis, feedparser, ipython. Python 3.14. Hosts editable installs of
    `~/tools/{glean, prospect, tui-test, personify-entry}` via
    `mamba run -n tools pip install -e <repo>`.
- `osrs-tools` (Python 3.9) and `osrswiki-tools` (Python 3.11) are
  long-lived specialized envs and are not interchangeable with the two
  above.
- The shell init block in `~/.zshrc` is the one written by
  `micromamba shell init --shell zsh --root-prefix ~/mamba`. Don't
  hand-edit the block.

## Don't create per-project `.venv`s

Per-project `.venv` directories drift between machines, duplicate big
dependency trees, and break in git worktrees that don't have a `.venv`.

- For numerical or geospatial work, use `scientific`.
- For TUIs and CLI tools, use `tools` with `pip install -e` of the local
  source repo.
- If a project genuinely needs a different Python version or an
  incompatible package set, create a named env under `~/mamba/envs/` and
  document it in this policy.
- Existing `.venv` directories that predate the shared envs may stay until
  the project is migrated. New `.venv` directories should not be created.

## Resolve Python at runtime in scripts

Scripts that need a specific interpreter should not hard-code
`$PROJECT_ROOT/.venv/bin/python`. Use a fallback chain:

```bash
PYTHON_BIN="${MYAPP_PYTHON:-}"
if [[ -z "$PYTHON_BIN" ]]; then
  if [[ -x "$PROJECT_ROOT/.venv/bin/python" ]]; then
    PYTHON_BIN="$PROJECT_ROOT/.venv/bin/python"
  elif [[ -x "$HOME/mamba/envs/scientific/bin/python" ]]; then
    PYTHON_BIN="$HOME/mamba/envs/scientific/bin/python"
  elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v python3)"
  else
    echo "No Python interpreter found." >&2
    exit 1
  fi
fi
```

Replace `scientific` with the env the script actually needs. `mamba run -n
<env> python …` works too and is slightly cleaner when the script is
short.

## `~/.local/bin/*` wrappers are generated

The wrappers in `~/.local/bin/` (glean, tui-test, paper-intake, tool-sync,
agent-recipes-tool, ssh-derecho-auto) are generated by
`~/tools/tool-sync/tool-sync.py`. Editing the wrappers in place gets
reverted on the next invocation.

- To change a wrapper, edit `wrapper_content()` in
  `~/tools/tool-sync/tool-sync.py`.
- Commit and push the change so the other machine's `tool-sync` pulls it
  on next invocation.
- The wrapper chain should prefer `~/mamba/envs/tools/bin/<cmd>` first,
  then the project `.venv`, then `/usr/bin/python3 -m <module>` as the
  stdlib-only fallback.

## Leave `/usr/bin/python3` alone

The system Python 3 (Xcode CLT 3.9.6) is on the hot path:

- `~/.zshrc` runs `python3 ~/.local/bin/ensure-tools-git.py` on every
  prompt.
- Every `~/.local/bin/*` wrapper falls back to `/usr/bin/python3 -m
  <module>` when no env or `.venv` is found.

Don't `pip install --user` into it, don't replace it, don't symlink it.
The packages it imports (feedparser, pillow, openpyxl, etc.) live under
`~/Library/Python/3.9/lib/python/site-packages` and should stay there.

## Homebrew `micromamba` periodic upgrade

The Homebrew bottle for `micromamba` links against rolling C++
dependencies (simdjson, fmt, libsolv). When simdjson bumps SOVERSION,
existing micromamba bottles stop loading with:

```text
dyld[…]: Library not loaded: /opt/homebrew/opt/simdjson/lib/libsimdjson.NN.dylib
  Referenced from: /opt/homebrew/Cellar/micromamba/X.Y.Z/lib/libmamba.M.dylib
```

Recovery is one command:

```bash
brew update && brew upgrade micromamba
```

Don't switch to miniforge3 or conda over this. The shared envs and the
`~/.zshrc` init block both keep working through the upgrade.

## Don't run `brew` over non-interactive SSH on `home`

`home` has no `~/.zprofile` doing `eval "$(brew shellenv)"`, so non-login
shells, including `ssh home 'brew ...'`, do not see `brew` on PATH. Use the
full path `/opt/homebrew/bin/brew` for SSH-driven brew operations on `home`,
or fix the profile separately.

## NCAR Derecho

Use NCAR's centrally-managed Python Library (NPL), not a personal mamba
install.

- For most analysis work: `module load conda` followed by
  `conda activate npl-2025X` (or `npl` for the rolling default).
- For older scripts: `module load python` continues to load Cray Python
  with numpy/scipy/h5py wheels.
- Do not install miniforge or mambaforge under `$HOME` on Derecho.
  `$HOME` quota is tight, and conda-forge `mpi4py` linked against
  conda-forge's MPI is not ABI-compatible with cray-mpich, which silently
  breaks multi-rank Python jobs.
- If a project genuinely needs a package NPL doesn't carry, create one
  named env under `$WORK/conda/envs/` using NPL's own `conda`, not a
  fresh installer.

## Adding a new env

When a new persistent env is created:

1. Place it under `~/mamba/envs/<name>/` on both machines.
2. Add the env name, Python version, and intended use to the canonical
   list at the top of this policy.
3. If the env is for a tool with a `~/.local/bin/` wrapper, update the
   wrapper generator in `~/tools/tool-sync/tool-sync.py` to prefer the
   new env's bin.

# External-Facing Prose Registry

Projects with editable prose must keep a `.prose-files.json` registry at the
project root. Register prose files when they are created or first edited, using
paths relative to the project root.

Use this schema:

```json
{
  "version": 1,
  "files": {
    "path/to/file.md": {
      "audience": "external",
      "description": "Short description of the audience and purpose",
      "proofread": {
        "sha256": "current-file-sha256-after-proofreading",
        "by": "proofreader subagent",
        "date": "YYYY-MM-DD",
        "notes": "Brief record of what was checked"
      }
    },
    "notes/internal-context.md": {
      "audience": "internal",
      "description": "Private notes for Osamu and agents"
    }
  }
}
```

Classify a file as `external` if the intended reader is someone other than
Osamu or the agent. Examples include authors, editors, students, collaborators,
department colleagues, grant reviewers, public readers, and future applicants.
Draft status does not make a file internal. If the file is being prepared for
someone else to read, it is external-facing.

Classify a file as `internal` only when it is private working context: notes,
scratch drafts, extracted paper text, local plans, analysis logs, agent
instructions, or implementation documentation meant for Osamu and agents.

Before finishing a turn that creates or edits an external-facing prose file,
spawn a proofreader subagent. The proofreader should read the changed file, the
nearest `AGENTS.md` or `CLAUDE.md`, the writing-style files, and any
file-specific instructions. Ask it to flag concrete issues in voice, clarity,
audience fit, correctness, and compliance with the relevant instructions. Do
not ask it to rewrite wholesale. Apply needed edits, then update the registry's
`proofread.sha256` to the current file hash. On macOS, compute it with:

```bash
shasum -a 256 path/to/file
```

If several external-facing files are part of the same deliverable, one
proofreader subagent can review them together as long as the registry records a
current hash for each file.
