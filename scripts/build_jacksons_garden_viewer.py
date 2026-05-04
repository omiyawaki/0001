#!/usr/bin/env python3
"""Build a local browser viewer for Jackson's Garden measurement review."""

from __future__ import annotations

import argparse
import json
import math
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from PIL import Image
from pyproj import Transformer


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LAYERS = PROJECT_ROOT / "build" / "jacksons-garden-layers" / "layers.json"
DEFAULT_SUMMARY = PROJECT_ROOT / "build" / "fitbit-jacksons-garden" / "jacksons-garden-summary.json"
DEFAULT_CANDIDATES = PROJECT_ROOT / "geometry" / "jacksons-garden" / "fitbit-loop-candidates.geojson"
DEFAULT_RAW_TRACK = PROJECT_ROOT / "geometry" / "jacksons-garden" / "fitbit-raw-track.geojson"
DEFAULT_COMPLETE_LAPS = PROJECT_ROOT / "geometry" / "jacksons-garden" / "fitbit-complete-laps.geojson"
DEFAULT_APPLE_HEALTH_CANDIDATES = PROJECT_ROOT / "build" / "apple-health" / "apple-health-jacksons-garden-candidates.geojson"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "build" / "jacksons-garden-viewer"
DEFAULT_DOWNLOADED_ORTHO = PROJECT_ROOT / "build" / "jacksons-garden-layers" / "schenectady-2024-download-crop.png"
DEFAULT_FEMA_DEM_HILLSHADE = PROJECT_ROOT / "build" / "jacksons-garden-layers" / "fema-2019-dem-hillshade.png"
DEFAULT_FEMA_DEM_SLOPE = PROJECT_ROOT / "build" / "jacksons-garden-layers" / "fema-2019-dem-slope.png"
DEFAULT_FEMA_LAS_RELIEF = PROJECT_ROOT / "build" / "jacksons-garden-layers" / "fema-2019-las-local-relief.png"
DEFAULT_FEMA_LAS_ELEVATION = PROJECT_ROOT / "build" / "jacksons-garden-layers" / "fema-2019-las-ground-elevation.png"
DEFAULT_FEMA_LAS_INTENSITY = PROJECT_ROOT / "build" / "jacksons-garden-layers" / "fema-2019-las-intensity.png"
DEFAULT_FEMA_LAS_DENSITY = PROJECT_ROOT / "build" / "jacksons-garden-layers" / "fema-2019-las-density.png"
DEFAULT_FEMA_LAS_GRADIENT = PROJECT_ROOT / "build" / "jacksons-garden-layers" / "fema-2019-las-elevation-gradient.png"


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def norm_from_lonlat(lon: float, lat: float, transformer: Transformer, bbox: list[float]) -> list[float]:
    x, y = transformer.transform(lon, lat)
    nx = (x - bbox[0]) / (bbox[2] - bbox[0])
    ny = (bbox[3] - y) / (bbox[3] - bbox[1])
    return [round(float(nx), 6), round(float(ny), 6)]


def line_segments(feature: dict[str, Any], transformer: Transformer, bbox: list[float]) -> list[list[list[float]]]:
    geom = feature["geometry"]
    if geom["type"] == "LineString":
        return [[norm_from_lonlat(lon, lat, transformer, bbox) for lon, lat, *_ in geom["coordinates"]]]
    if geom["type"] == "MultiLineString":
        return [
            [norm_from_lonlat(lon, lat, transformer, bbox) for lon, lat, *_ in line]
            for line in geom["coordinates"]
        ]
    return []


def point_record(feature: dict[str, Any], transformer: Transformer, bbox: list[float]) -> dict[str, Any] | None:
    geom = feature["geometry"]
    if geom["type"] != "Point":
        return None
    lon, lat, *_ = geom["coordinates"]
    return {"id": feature.get("id"), "point": norm_from_lonlat(lon, lat, transformer, bbox), "properties": feature.get("properties", {})}


def line_length_web_mercator(coords: np.ndarray) -> float:
    closed = np.vstack([coords, coords[0]])
    return float(np.hypot(np.diff(closed[:, 0]), np.diff(closed[:, 1])).sum())


def selected_candidate_samples(candidates: dict[str, Any], bbox: list[float], dem_path: Path) -> list[dict[str, Any]]:
    selected = None
    for feature in candidates["features"]:
        props = feature.get("properties", {})
        if props.get("selected") is True and feature["geometry"]["type"] == "LineString":
            selected = feature
            break
    if selected is None:
        return []
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    coords_lonlat = selected["geometry"]["coordinates"]
    if coords_lonlat[0][:2] == coords_lonlat[-1][:2]:
        coords_lonlat = coords_lonlat[:-1]
    xs, ys = transformer.transform(
        [coord[0] for coord in coords_lonlat],
        [coord[1] for coord in coords_lonlat],
    )
    coords = np.column_stack([xs, ys])
    closed = np.vstack([coords, coords[0]])
    segment_lengths = np.hypot(np.diff(closed[:, 0]), np.diff(closed[:, 1]))
    stations = np.r_[0.0, np.cumsum(segment_lengths[:-1])]
    length = line_length_web_mercator(coords)

    elevations: list[float | None] = []
    with rasterio.open(dem_path) as dataset:
        samples = list(dataset.sample([(float(x), float(y)) for x, y in coords]))
        nodata = dataset.nodata
    for sample in samples:
        value = float(sample[0])
        if nodata is not None and abs(value - float(nodata)) < 1e-9:
            elevations.append(None)
        elif value <= -9990 or not math.isfinite(value):
            elevations.append(None)
        else:
            elevations.append(round(value, 3))

    samples_out = []
    for index, ((lon, lat, *_), station, elevation) in enumerate(zip(coords_lonlat, stations, elevations, strict=True)):
        samples_out.append(
            {
                "index": index,
                "stationM": round(float(station), 3),
                "lapPct": round(100.0 * float(station) / length, 2),
                "lon": round(float(lon), 8),
                "lat": round(float(lat), 8),
                "elevationM": elevation,
                "point": norm_from_lonlat(float(lon), float(lat), transformer, bbox),
            }
        )
    return samples_out


def image_size(path: Path) -> list[int]:
    with Image.open(path) as image:
        return [int(image.width), int(image.height)]


def copy_layer_assets(
    layers: dict[str, Any],
    output_dir: Path,
    downloaded_ortho: Path | None,
    optional_layers: dict[str, Path],
) -> tuple[dict[str, str], dict[str, list[int]]]:
    for stale_name in [
        "ortho.png",
        "orthoDownload.png",
        "orthoMapServer.png",
        "demHillshade.png",
        "demSlope.png",
        "femaDemHillshade.png",
        "femaDemSlope.png",
        "femaLasRelief.png",
        "femaLasElevation.png",
        "femaLasIntensity.png",
        "femaLasDensity.png",
        "femaLasGradient.png",
    ]:
        stale_path = output_dir / stale_name
        if stale_path.exists():
            stale_path.unlink()

    assets: dict[str, Path] = {}
    if downloaded_ortho and downloaded_ortho.exists():
        assets["orthoDownload"] = downloaded_ortho
        assets["orthoMapServer"] = Path(layers["ortho"]["path"])
    else:
        assets["ortho"] = Path(layers["ortho"]["path"])
    assets["demHillshade"] = Path(layers["dem"]["hillshade_png"])
    assets["demSlope"] = Path(layers["dem"]["slope_png"])
    for key, source in optional_layers.items():
        if source.exists():
            assets[key] = source

    copied: dict[str, str] = {}
    sizes: dict[str, list[int]] = {}
    for key, source in assets.items():
        suffix = source.suffix or ".png"
        target = output_dir / f"{key}{suffix}"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        copied[key] = target.name
        sizes[key] = image_size(target)
    return copied, sizes


def html() -> str:
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Jackson's Garden Loop Review</title>
  <link rel="stylesheet" href="styles.css">
</head>
<body>
  <main class="shell">
    <section class="viewer">
      <div class="toolbar">
        <label>Layer <select id="layerSelect"></select></label>
        <div id="overlayControls"></div>
        <button id="resetView" type="button">Reset</button>
      </div>
      <canvas id="mapCanvas"></canvas>
    </section>
    <aside class="panel">
      <h1>Jackson's Garden Loop</h1>
      <section>
        <h2>Hover</h2>
        <dl id="hoverFields" class="fields"></dl>
      </section>
      <section>
        <h2>Method</h2>
        <dl id="methodFields" class="fields compact"></dl>
      </section>
      <section>
        <h2>Markers</h2>
        <div class="markerActions">
          <button id="copyMarkers" type="button">Copy JSON</button>
          <button id="downloadMarkers" type="button">Download</button>
          <button id="clearMarkers" type="button">Clear</button>
        </div>
        <ol id="markerList" class="markers"></ol>
      </section>
    </aside>
  </main>
  <script src="viewer-data.js"></script>
  <script src="viewer.js"></script>
</body>
</html>
"""


def css() -> str:
    return """:root {
  color-scheme: dark;
  --bg: #101316;
  --panel: #171c21;
  --panel-2: #20262c;
  --text: #eef2f5;
  --muted: #aab5bd;
  --line: #303941;
  --accent: #21c7d9;
  --warn: #ffca3a;
}
* { box-sizing: border-box; }
html, body { margin: 0; height: 100%; background: var(--bg); color: var(--text); font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; letter-spacing: 0; }
button, select { color: var(--text); background: var(--panel-2); border: 1px solid var(--line); border-radius: 6px; font: inherit; min-height: 32px; }
button { padding: 0 10px; cursor: pointer; }
button:hover, select:hover { border-color: var(--accent); }
select { padding: 0 28px 0 8px; }
.shell { display: grid; grid-template-columns: minmax(0, 1fr) 360px; height: 100vh; min-height: 0; }
.viewer { display: grid; grid-template-rows: auto minmax(0, 1fr); min-width: 0; min-height: 0; }
.toolbar { display: flex; align-items: center; gap: 10px; padding: 10px; border-bottom: 1px solid var(--line); background: #151a1f; overflow-x: auto; }
.toolbar label, #overlayControls label { display: inline-flex; align-items: center; gap: 7px; color: var(--muted); white-space: nowrap; }
#overlayControls { display: flex; align-items: center; gap: 8px; }
#overlayControls label { padding: 4px 7px; border: 1px solid var(--line); border-radius: 6px; }
input[type="checkbox"] { accent-color: var(--accent); }
#mapCanvas { width: 100%; height: 100%; display: block; cursor: crosshair; background: #080a0c; }
.panel { min-width: 0; overflow: auto; border-left: 1px solid var(--line); background: var(--panel); padding: 14px; }
h1 { margin: 0 0 14px; font-size: 19px; font-weight: 750; }
h2 { margin: 18px 0 8px; color: var(--muted); font-size: 12px; font-weight: 750; text-transform: uppercase; }
.fields { display: grid; grid-template-columns: minmax(116px, auto) minmax(0, 1fr); gap: 6px 10px; margin: 0; font-size: 13px; }
.fields dt { color: var(--muted); }
.fields dd { margin: 0; overflow-wrap: anywhere; }
.fields.compact { grid-template-columns: minmax(150px, auto) minmax(0, 1fr); }
.markerActions { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-bottom: 8px; }
.markers { margin: 0; padding-left: 24px; font-size: 13px; }
.markers li { padding: 7px 0; border-top: 1px solid var(--line); }
.markerMain { color: var(--warn); font-weight: 750; }
.markerSub { color: var(--muted); margin-top: 2px; }
@media (max-width: 900px) {
  .shell { grid-template-columns: 1fr; grid-template-rows: minmax(0, 1fr) 42vh; }
  .panel { border-left: 0; border-top: 1px solid var(--line); }
}
"""


def js() -> str:
    return """const data = window.JACKSONS_GARDEN_VIEWER_DATA;
const canvas = document.getElementById("mapCanvas");
const ctx = canvas.getContext("2d");
const layerSelect = document.getElementById("layerSelect");
const overlayControls = document.getElementById("overlayControls");
const hoverFields = document.getElementById("hoverFields");
const methodFields = document.getElementById("methodFields");
const markerList = document.getElementById("markerList");
let baseImages = {};
let activeLayer = data.layers[0].id;
let overlayVisible = Object.fromEntries(data.overlays.map(o => [o.id, o.visible]));
let view = { scale: 1, x: 0, y: 0 };
let pointer = null;
let markers = [];
let dragging = false;
let dragStart = null;

function fieldList(el, rows) {
  el.innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${v ?? "-"}</dd>`).join("");
}

function loadImages() {
  return Promise.all(data.layers.map(layer => new Promise(resolve => {
    const img = new Image();
    img.onload = () => { baseImages[layer.id] = img; resolve(); };
    img.src = layer.src;
  })));
}

function setupControls() {
  layerSelect.innerHTML = data.layers.map(layer => `<option value="${layer.id}">${layer.label}</option>`).join("");
  layerSelect.value = activeLayer;
  layerSelect.addEventListener("change", () => { activeLayer = layerSelect.value; draw(); });
  overlayControls.innerHTML = data.overlays.map(o => `<label><input type="checkbox" data-overlay="${o.id}" ${o.visible ? "checked" : ""}>${o.label}</label>`).join("");
  overlayControls.querySelectorAll("input").forEach(input => {
    input.addEventListener("change", () => { overlayVisible[input.dataset.overlay] = input.checked; draw(); });
  });
  document.getElementById("resetView").addEventListener("click", () => { resetView(); draw(); });
  document.getElementById("clearMarkers").addEventListener("click", () => { markers = []; renderMarkers(); draw(); });
  document.getElementById("copyMarkers").addEventListener("click", async () => {
    await navigator.clipboard.writeText(JSON.stringify(markers, null, 2));
  });
  document.getElementById("downloadMarkers").addEventListener("click", () => {
    const blob = new Blob([JSON.stringify(markers, null, 2)], {type: "application/json"});
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = "jacksons-garden-markers.json"; a.click();
    URL.revokeObjectURL(url);
  });
}

function resetView() {
  const world = data.world;
  if (!world || !canvas.width || !canvas.height) return;
  const fit = Math.min(canvas.width / world.width, canvas.height / world.height);
  view.scale = fit;
  view.x = (canvas.width - world.width * fit) / 2;
  view.y = (canvas.height - world.height * fit) / 2;
}

function resize() {
  const rect = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  canvas.width = Math.max(1, Math.round(rect.width * ratio));
  canvas.height = Math.max(1, Math.round(rect.height * ratio));
  resetView();
  draw();
}

function toCanvas(point) {
  const world = data.world;
  return [view.x + point[0] * world.width * view.scale, view.y + point[1] * world.height * view.scale];
}

function fromCanvas(x, y) {
  const world = data.world;
  return [(x - view.x) / (world.width * view.scale), (y - view.y) / (world.height * view.scale)];
}

function drawPath(segments, color, width, alpha, dashed) {
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.strokeStyle = color;
  ctx.lineWidth = width * (window.devicePixelRatio || 1);
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.setLineDash(dashed ? [6, 5] : []);
  for (const segment of segments) {
    if (segment.length < 2) continue;
    ctx.beginPath();
    const first = toCanvas(segment[0]);
    ctx.moveTo(first[0], first[1]);
    for (const point of segment.slice(1)) {
      const px = toCanvas(point);
      ctx.lineTo(px[0], px[1]);
    }
    ctx.stroke();
  }
  ctx.restore();
}

function draw() {
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const img = baseImages[activeLayer];
  if (!img) return;
  const world = data.world;
  ctx.imageSmoothingEnabled = true;
  ctx.drawImage(img, view.x, view.y, world.width * view.scale, world.height * view.scale);
  for (const overlay of data.overlays) {
    if (!overlayVisible[overlay.id]) continue;
    drawPath(overlay.segments, overlay.color, overlay.width, overlay.alpha, overlay.dashed);
  }
  for (const point of data.points) {
    const p = toCanvas(point.point);
    ctx.save();
    ctx.fillStyle = point.color || "#f72585";
    ctx.strokeStyle = "#101316";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(p[0], p[1], 5, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.restore();
  }
  for (const marker of markers) {
    const p = toCanvas(marker.point);
    ctx.save();
    ctx.fillStyle = "#ffca3a";
    ctx.strokeStyle = "#101316";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(p[0], p[1], 6, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.restore();
  }
  if (pointer?.nearest) {
    const p = toCanvas(pointer.nearest.point);
    ctx.save();
    ctx.strokeStyle = "#ffca3a";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(p[0], p[1], 8, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
  }
}

function nearestSample(normPoint) {
  let best = null;
  let bestD = Infinity;
  for (const sample of data.samples) {
    const dx = sample.point[0] - normPoint[0];
    const dy = sample.point[1] - normPoint[1];
    const d = dx * dx + dy * dy;
    if (d < bestD) { bestD = d; best = sample; }
  }
  return best;
}

function updateHover(normPoint) {
  const nearest = nearestSample(normPoint);
  pointer = { point: normPoint, nearest };
  if (!nearest) return;
  fieldList(hoverFields, [
    ["station", `${nearest.stationM.toFixed(1)} m`],
    ["lap", `${nearest.lapPct.toFixed(1)}%`],
    ["lat/lon", `${nearest.lat.toFixed(7)}, ${nearest.lon.toFixed(7)}`],
    ["elevation", nearest.elevationM == null ? "-" : `${nearest.elevationM.toFixed(2)} m`],
    ["candidate", `${data.summary.selected_length_m.toFixed(3)} m / ${(data.summary.selected_length_m / 1609.344).toFixed(4)} mi`]
  ]);
}

function renderMarkers() {
  markerList.innerHTML = markers.map((m, i) => `<li><div class="markerMain">${i + 1}. ${m.stationM.toFixed(1)} m</div><div class="markerSub">${m.lat.toFixed(7)}, ${m.lon.toFixed(7)}</div></li>`).join("");
}

function canvasPoint(event) {
  const rect = canvas.getBoundingClientRect();
  const ratio = window.devicePixelRatio || 1;
  return [(event.clientX - rect.left) * ratio, (event.clientY - rect.top) * ratio];
}

canvas.addEventListener("mousemove", event => {
  const [x, y] = canvasPoint(event);
  if (dragging) {
    view.x = dragStart.viewX + (x - dragStart.x);
    view.y = dragStart.viewY + (y - dragStart.y);
    draw();
    return;
  }
  updateHover(fromCanvas(x, y));
  draw();
});
canvas.addEventListener("mousedown", event => {
  const [x, y] = canvasPoint(event);
  dragging = true;
  dragStart = { x, y, viewX: view.x, viewY: view.y };
});
canvas.addEventListener("mouseup", () => { dragging = false; });
canvas.addEventListener("mouseleave", () => { dragging = false; });
canvas.addEventListener("click", event => {
  if (!pointer?.nearest) return;
  const marker = { ...pointer.nearest, point: pointer.nearest.point };
  markers.push(marker);
  renderMarkers();
  draw();
});
canvas.addEventListener("wheel", event => {
  event.preventDefault();
  const [x, y] = canvasPoint(event);
  const before = fromCanvas(x, y);
  const factor = Math.exp(-event.deltaY * 0.001);
  view.scale = Math.max(0.05, Math.min(80, view.scale * factor));
  const world = data.world;
  view.x = x - before[0] * world.width * view.scale;
  view.y = y - before[1] * world.height * view.scale;
  draw();
}, { passive: false });

fieldList(methodFields, [
  ["selected", data.summary.selected_candidate],
  ["length", `${data.summary.selected_length_m.toFixed(3)} m`],
  ["complete laps", data.summary.complete_laps],
  ["GPS points", data.summary.gps_point_count],
  ["raw lap median", `${data.summary.median_raw_lap_length_m.toFixed(3)} m`],
  ["raw lap sd", `${data.summary.std_raw_lap_length_m.toFixed(3)} m`],
  ["time window", `${data.summary.complete_lap_start_time_utc} to ${data.summary.complete_lap_end_time_utc}`]
]);

setupControls();
loadImages().then(() => {
  resize();
  window.addEventListener("resize", resize);
});
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--layers", type=Path, default=DEFAULT_LAYERS)
    parser.add_argument("--summary", type=Path, default=DEFAULT_SUMMARY)
    parser.add_argument("--candidates", type=Path, default=DEFAULT_CANDIDATES)
    parser.add_argument("--raw-track", type=Path, default=DEFAULT_RAW_TRACK)
    parser.add_argument("--complete-laps", type=Path, default=DEFAULT_COMPLETE_LAPS)
    parser.add_argument("--apple-health-candidates", type=Path, default=DEFAULT_APPLE_HEALTH_CANDIDATES)
    parser.add_argument("--downloaded-ortho-png", type=Path, default=DEFAULT_DOWNLOADED_ORTHO)
    parser.add_argument("--fema-dem-hillshade", type=Path, default=DEFAULT_FEMA_DEM_HILLSHADE)
    parser.add_argument("--fema-dem-slope", type=Path, default=DEFAULT_FEMA_DEM_SLOPE)
    parser.add_argument("--fema-las-relief", type=Path, default=DEFAULT_FEMA_LAS_RELIEF)
    parser.add_argument("--fema-las-elevation", type=Path, default=DEFAULT_FEMA_LAS_ELEVATION)
    parser.add_argument("--fema-las-intensity", type=Path, default=DEFAULT_FEMA_LAS_INTENSITY)
    parser.add_argument("--fema-las-density", type=Path, default=DEFAULT_FEMA_LAS_DENSITY)
    parser.add_argument("--fema-las-gradient", type=Path, default=DEFAULT_FEMA_LAS_GRADIENT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    layers = load_json(args.layers)
    summary = load_json(args.summary)
    candidates = load_json(args.candidates)
    raw_track = load_json(args.raw_track)
    complete_laps = load_json(args.complete_laps)
    apple_health_candidates = load_json(args.apple_health_candidates) if args.apple_health_candidates.exists() else None
    bbox = layers["crop"]["bbox_epsg3857"]
    transformer = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    optional_layers = {
        "femaDemHillshade": args.fema_dem_hillshade,
        "femaDemSlope": args.fema_dem_slope,
        "femaLasRelief": args.fema_las_relief,
        "femaLasElevation": args.fema_las_elevation,
        "femaLasIntensity": args.fema_las_intensity,
        "femaLasDensity": args.fema_las_density,
        "femaLasGradient": args.fema_las_gradient,
    }
    assets, asset_sizes = copy_layer_assets(layers, args.output_dir, args.downloaded_ortho_png, optional_layers)

    overlays: list[dict[str, Any]] = []
    overlays.append(
        {
            "id": "raw_track",
            "label": "raw GPS",
            "color": "#7aa7ff",
            "width": 1.1,
            "alpha": 0.48,
            "visible": True,
            "dashed": False,
            "segments": [segment for feature in raw_track["features"] for segment in line_segments(feature, transformer, bbox)],
        }
    )
    overlays.append(
        {
            "id": "complete_laps",
            "label": "complete laps",
            "color": "#ffffff",
            "width": 0.65,
            "alpha": 0.16,
            "visible": True,
            "dashed": False,
            "segments": [segment for feature in complete_laps["features"] for segment in line_segments(feature, transformer, bbox)],
        }
    )
    if apple_health_candidates is not None:
        overlays.append(
            {
                "id": "apple_health_candidates",
                "label": "Apple Health candidates",
                "color": "#34d399",
                "width": 1.6,
                "alpha": 0.72,
                "visible": True,
                "dashed": False,
                "segments": [
                    segment
                    for feature in apple_health_candidates["features"]
                    for segment in line_segments(feature, transformer, bbox)
                ],
            }
        )
    candidate_styles = {
        "median_smoothed": ("best estimate", "#ffca3a", 2.7, 0.95, True, False),
        "median_unsmoothed": ("median unsmoothed", "#2dd4bf", 1.4, 0.65, False, True),
        "mean_smoothed": ("mean smoothed", "#f472b6", 1.3, 0.58, False, True),
        "mean_unsmoothed": ("mean unsmoothed", "#a78bfa", 1.1, 0.45, False, True),
    }
    points: list[dict[str, Any]] = []
    for feature in candidates["features"]:
        props = feature.get("properties", {})
        candidate_id = props.get("candidate_id")
        if feature["geometry"]["type"] == "Point":
            point = point_record(feature, transformer, bbox)
            if point:
                point["color"] = "#f72585"
                points.append(point)
            continue
        if candidate_id not in candidate_styles:
            continue
        label, color, width, alpha, visible, dashed = candidate_styles[candidate_id]
        overlays.append(
            {
                "id": candidate_id,
                "label": label,
                "color": color,
                "width": width,
                "alpha": alpha,
                "visible": visible,
                "dashed": dashed,
                "segments": line_segments(feature, transformer, bbox),
            }
        )
    samples = selected_candidate_samples(candidates, bbox, Path(layers["dem"]["path"]))

    layer_rows: list[dict[str, Any]] = []
    if "orthoDownload" in assets:
        layer_rows.append(
            {
                "id": "orthoDownload",
                "label": "2024 ortho download",
                "src": assets["orthoDownload"],
                "size": asset_sizes["orthoDownload"],
            }
        )
        layer_rows.append(
            {
                "id": "orthoMapServer",
                "label": "2024 ortho map export",
                "src": assets["orthoMapServer"],
                "size": asset_sizes["orthoMapServer"],
            }
        )
    else:
        layer_rows.append(
            {
                "id": "ortho",
                "label": "2024 ortho map export",
                "src": assets["ortho"],
                "size": asset_sizes["ortho"],
            }
        )
    layer_rows.extend(
        [
            {"id": "demHillshade", "label": "DEM hillshade", "src": assets["demHillshade"], "size": asset_sizes["demHillshade"]},
            {"id": "demSlope", "label": "DEM slope", "src": assets["demSlope"], "size": asset_sizes["demSlope"]},
        ]
    )
    optional_layer_labels = {
        "femaDemHillshade": "FEMA 2019 DEM hillshade",
        "femaDemSlope": "FEMA 2019 DEM slope",
        "femaLasRelief": "FEMA 2019 LAS local relief",
        "femaLasElevation": "FEMA 2019 LAS ground elevation",
        "femaLasIntensity": "FEMA 2019 LAS intensity",
        "femaLasDensity": "FEMA 2019 LAS density",
        "femaLasGradient": "FEMA 2019 LAS elevation gradient",
    }
    for key, label in optional_layer_labels.items():
        if key in assets:
            layer_rows.append({"id": key, "label": label, "src": assets[key], "size": asset_sizes[key]})
    reference_size = layer_rows[0]["size"]
    bbox_width = float(bbox[2] - bbox[0])
    bbox_height = float(bbox[3] - bbox[1])
    world = {
        "width": reference_size[0],
        "height": max(1, round(reference_size[0] * bbox_height / bbox_width)),
    }

    viewer_data = {
        "layers": layer_rows,
        "world": world,
        "overlays": overlays,
        "points": points,
        "samples": samples,
        "summary": summary,
        "sources": {
            "layers": str(args.layers),
            "summary": str(args.summary),
            "candidates": str(args.candidates),
            "raw_track": str(args.raw_track),
            "complete_laps": str(args.complete_laps),
        },
    }
    write_text(args.output_dir / "index.html", html())
    write_text(args.output_dir / "styles.css", css())
    write_text(args.output_dir / "viewer.js", js())
    write_text(args.output_dir / "viewer-data.js", f"window.JACKSONS_GARDEN_VIEWER_DATA = {json.dumps(viewer_data, separators=(',', ':'))};\n")
    print(args.output_dir / "index.html")


if __name__ == "__main__":
    main()
