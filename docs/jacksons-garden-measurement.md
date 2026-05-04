# Jackson's Garden Loop Measurement

Jackson's Garden is a second candidate measured track for the Laps app. This
document records the current reproducible review workflow. The track is not yet
added to the app as a production track.

## Location

- Name: Jackson's Garden Loop
- Center: `42°49'08.0"N 73°55'39.9"W`
- Decimal: `42.81888888888889, -73.92775`
- Config: `config/jacksons-garden.yaml`

## Source Discovery

Run:

```bash
scripts/query_site_sources.py --config config/jacksons-garden.yaml
```

Output:

```text
build/jacksons-garden-sources/sources.json
```

The AOI intersects 2024 NYS orthoimagery and the NYS `Latest_DEM` 1 m DEM
service. The source query also checks the NYS ortho tile index at the site
coordinate. At this point, the newest/highest public NYS ortho tile hit is
`ind24e_one_ft_4bd`, so the 2024 source imagery is 1 ft/pixel rather than the
half-foot imagery available in some other NYS areas. The latest LiDAR index
reports both `Capital District 2008` and `FEMA 2019`; `Latest_DEM` is used as a
scriptable DEM source for review.

## Imagery And DEM Crops

Run:

```bash
scripts/export_jacksons_garden_layers.py --config config/jacksons-garden.yaml
```

Outputs:

```text
data/interim/jacksons-garden/ortho-2024.png
data/interim/jacksons-garden/latest-dem.tif
build/jacksons-garden-layers/latest-dem-hillshade.png
build/jacksons-garden-layers/latest-dem-slope.png
build/jacksons-garden-layers/layers.json
```

The crop is a 190 m radius around the configured center. The 2024 ortho crop is
exported from the ArcGIS map service at about `0.18 m/px`, but the underlying
map cache is coarser than that request. Treat this as a quick-look comparison
layer, not the preferred source imagery.

For the preferred ortho source, download the Schenectady 2024 source package
and extract the same crop:

```bash
mkdir -p data/raw/ortho
curl -L -o data/raw/ortho/city_Schenectady_sp24.zip \
  https://gisdata.ny.gov/ortho/nysdop11/schenectady/spcs/zips/city_Schenectady_sp24.zip

scripts/extract_downloaded_ortho_crop.py \
  --config config/jacksons-garden.yaml \
  --zip data/raw/ortho/city_Schenectady_sp24.zip \
  --crop-metadata build/jacksons-garden-layers/layers.json \
  --mapserver-png data/interim/jacksons-garden/ortho-2024.png \
  --output-tif data/interim/jacksons-garden/schenectady-2024-download-crop.tif \
  --output-png build/jacksons-garden-layers/schenectady-2024-download-crop.png \
  --comparison-png build/jacksons-garden-layers/ortho-mapserver-vs-download.png \
  --metadata-output build/jacksons-garden-layers/schenectady-2024-download-crop.json
```

The current crop is extracted from tile
`e_06451452_12_22500_4bd_2024.jp2`, with a 1 ft source pixel size in
`EPSG:6537`.

## Fitbit GPS Track

The downloaded Google Takeout/Fitbit export is expected at:

```text
~/Downloads/Takeout/Fitbit
```

The current matching GPS file is:

```text
Physical Activity_GoogleData/gps_location_2026-04-17.csv
```

The corresponding Fitbit exercise summary is an auto-detected run on
`2026-04-17`, starting at `2026-04-17T15:04:12Z`. The daily GPS points overlap
that exercise and run from `2026-04-17T15:07:08Z` to
`2026-04-17T16:10:39Z` around Jackson's Garden.

Run:

```bash
scripts/build_jacksons_garden_track.py --config config/jacksons-garden.yaml
```

Outputs:

```text
geometry/jacksons-garden/fitbit-raw-track.geojson
geometry/jacksons-garden/fitbit-complete-laps.geojson
geometry/jacksons-garden/fitbit-loop-candidates.geojson
build/fitbit-jacksons-garden/jacksons-garden-summary.json
build/fitbit-jacksons-garden/jacksons-garden-fitbit-derived-loop.png
```

Current candidate summary:

- Unique GPS points: `3812`
- Complete laps split from repeated angular crossings: `32`
- Selected candidate: `median_smoothed`
- Selected length: `287.354 m`, `0.178554 mi`
- Median raw lap length: `291.691 m`
- Raw lap length standard deviation: `5.922 m`

The selected candidate is a light-smoothed median stack of all complete laps.
This is intentionally a review candidate, not a final production measurement.

## Review Viewer

Run:

```bash
scripts/build_jacksons_garden_viewer.py
```

Output:

```text
build/jacksons-garden-viewer/index.html
```

The viewer includes:

- 2024 NYS source orthoimagery from the downloaded Schenectady package.
- 2024 NYS map-export orthoimagery as a comparison layer.
- 1 m DEM hillshade.
- 1 m DEM slope.
- Raw Fitbit GPS trace.
- All 32 complete-lap raw segments.
- Median/mean stacked candidate geometries.
- Hover metadata along the selected candidate.

All raster layers are drawn in a shared normalized crop coordinate frame. This
matters because the source ortho, map-export ortho, and DEM products have
different native pixel dimensions; switching layers must not change the overlay
coordinate system.

This viewer is the next human-review point before deciding whether to refine
the geometry further or promote a candidate into the Laps app.
