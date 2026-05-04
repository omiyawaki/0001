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
reports both `Capital District 2008` and `FEMA 2019`; the tile-level LAS and
DEM indexes identify FEMA 2019 tile `18TWN865400` as the best LiDAR source at
this site.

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

## LiDAR And Elevation

The current best LiDAR source is the FEMA 2019 collection:

- Collection: `FEMA 2019`
- Nominal point spacing: `0.7 m`
- Direct LAS tile:
  `https://gisdata.ny.gov/elevation/LIDAR/FEMA_2019/Schenectady/18TWN865400.las`
- Direct 1 m bare-earth DEM tile:
  `https://gisdata.ny.gov/elevation/DEM/FEMA_2019_DEM/Schenectady/18TWN865400.tif`
- LAS index layer:
  `https://elevation.its.ny.gov/arcgis/rest/services/LAS_Indexes/FeatureServer/7`
- DEM index layer:
  `https://elevation.its.ny.gov/arcgis/rest/services/Dem_Indexes/FeatureServer/2`

The older intersecting alternative is `Capital District 2008`, with `1.3 m`
position spacing and a 2 m DEM. FEMA 2019 is newer and denser, so it is the
review source to use.

Download the FEMA 2019 tiles:

```bash
mkdir -p data/raw/lidar/fema_2019/schenectady
curl -L -o data/raw/lidar/fema_2019/schenectady/18TWN865400.tif \
  https://gisdata.ny.gov/elevation/DEM/FEMA_2019_DEM/Schenectady/18TWN865400.tif
curl -L -o data/raw/lidar/fema_2019/schenectady/18TWN865400.las \
  https://gisdata.ny.gov/elevation/LIDAR/FEMA_2019/Schenectady/18TWN865400.las
```

Then extract the shared viewer crop and LAS-derived layers:

```bash
scripts/extract_jacksons_garden_lidar.py
```

Outputs:

```text
data/interim/jacksons-garden/fema-2019-dem-crop.tif
data/interim/jacksons-garden/fema-2019-las-crop.npz
build/jacksons-garden-layers/fema-2019-dem-hillshade.png
build/jacksons-garden-layers/fema-2019-dem-slope.png
build/jacksons-garden-layers/fema-2019-las-density.png
build/jacksons-garden-layers/fema-2019-las-ground-elevation.png
build/jacksons-garden-layers/fema-2019-las-elevation-gradient.png
build/jacksons-garden-layers/fema-2019-las-intensity.png
build/jacksons-garden-layers/fema-2019-las-local-relief.png
build/jacksons-garden-layers/fema-2019-las-diagnostic.png
build/jacksons-garden-layers/fema-2019-lidar.json
```

Current LAS crop summary:

- Cropped points: `747,050`
- Ground-classified points: `185,855`
- Ground source for elevation layers: `classification 2 ground`
- 0.5 m review grid ground-filled cell fraction: `0.265`
- Classes present: unclassified, ground, low point/noise, high noise

The LAS point cloud is the higher-quality independent elevation source. The 1 m
DEM is useful terrain context, while the LAS-derived local relief, intensity,
and density layers are better for visually checking path/edge structure.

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

## Apple Health Cross-Check

The Apple Health export also contains route-backed workouts that can be scanned
against the Jackson loop candidate:

```bash
scripts/find_jacksons_garden_apple_health_routes.py
```

Outputs:

```text
build/apple-health/apple-health-jacksons-garden-candidates.csv
build/apple-health/apple-health-jacksons-garden-candidates.json
build/apple-health/apple-health-jacksons-garden-candidates.geojson
```

Current scan results from 287 Apple Health GPX routes:

- Jackson candidate routes: `2`
- Candidate activity type: `HKWorkoutActivityTypeWalking`
- `route_2026-04-24_11.54am.gpx`: about `3.91` observed laps on the sustained
  near-loop segment.
- `route_2026-04-24_3.03pm.gpx`: about `12.86` observed laps on the sustained
  near-loop segment.

These are independent Apple Watch walking traces, not the Fitbit/Pixel Watch
run used to derive the first candidate. They are useful for visual
cross-checking whether the stacked Fitbit loop is centered on the same walked
path. The generated GeoJSON is ignored by git because it contains precise
route locations.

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
- FEMA 2019 direct DEM hillshade and slope.
- FEMA 2019 LAS local relief, ground elevation, elevation gradient, intensity,
  and density.
- Apple Health Jackson candidate route overlay, when generated.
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
