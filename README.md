# 0001: Albany Greenway loop measurement and Laps

This repository has two parts:

1. A reproducible geospatial pipeline that measures the length of a
   neighborhood running loop (the Greenway N / Greenway S loop in Albany, NY)
   to within a few centimeters per lap, using only public GIS data.
2. **Laps**, a native macOS SwiftUI app that logs laps on measured tracks and
   turns them into distance, pace and elevation gain.

![Albany Greenway loop thumbnail](apps/Laps/Sources/Laps/Resources/TrackThumbnails/albany-greenway-1m.png)

## Why

For marathon training on a short loop, a small per-lap error compounds over
more than 100 laps. A 2 m error per lap is 200 m by the end of a long run.
Consumer GPS is not accurate enough to settle that, so I measured the loop
from public orthoimagery and LiDAR instead and built a logger around the
result.

## How the measurement works

The workflow is described in `docs/method.md` and `docs/data-sources.md`.
In short:

1. Pull a small imagery crop (NYS 2024 orthoimagery) and elevation data
   (FEMA 2019 LiDAR / NYS DEM) around the loop from public ArcGIS services.
2. Detect the curb edge. Several detectors and smoothers are compared in
   `scripts/run_geometry_experiments.py` (Hampel, total variation, spline,
   ridge, elastic net, Viterbi, hybrids).
3. Fuse imagery and LiDAR evidence, smooth the closed curve by wavelength,
   then fit sparse line and arc segments so no curve is tighter than the
   real curb.
4. Offset the curb inward by 1 m to get the running line, and compute its
   length and per-lap elevation gain.
5. Review the result in a local browser viewer
   (`scripts/build_loop_viewer.py`).

Every candidate geometry is a GeoJSON file under `geometry/`.

## Laps app

`apps/Laps` is a SwiftUI app (macOS 26, Swift 6.2) split into:

- `LapsCore`: measurement constants, loop/lap math, date formatting. No UI
  and no external dependencies.
- `Laps`: the app. Searchable track sidebar, entry form, run log, and Swift
  Charts graphs for laps, distance, pace and elevation gain.

Built-in tracks are the measured Greenway loop and lanes 1-6 of a standard
400 m track.

## Build and run

Python pipeline (macOS arm64, uses [Pixi](https://pixi.sh)):

```bash
pixi install
pixi run check        # verifies the scientific dependencies import
python scripts/build_baseline_geometry.py --help
```

Laps app:

```bash
cd apps/Laps
swift test            # LapsCore unit tests
swift run Laps
```

Known limitations:

- `apps/Laps/Package.swift` depends on a local shared package
  (`apple-app-tools`, the author's design-system and updater helpers) by absolute path,
  and `LapsCore/ProjectDataLocation.swift` hard-codes where the run log is
  stored. Both need editing to build elsewhere.
- Raw imagery and LiDAR downloads are not committed (see `.gitignore`); the
  scripts fetch or extract them.

## Data sources and licenses

Imagery, DEM and street centerlines come from New York State and Albany
County public GIS services (see `docs/data-sources.md`). Check each
provider's terms before redistributing raw downloads.

## License

Suggested: MIT for the code. Not yet applied; add a `LICENSE` file when this
is made public.
