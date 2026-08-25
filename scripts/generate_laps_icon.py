#!/usr/bin/env python3
"""Generate the Laps Icon Composer source from measured Greenway geometry.

The shipping construction is a single filled ring (the running line buffered
into a band with a real hole). Icon Composer owns canvas fill, glass, specular
highlights, and appearance variants. Do not bake those into the SVG.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
from pathlib import Path
from typing import Any

import numpy as np
from pyproj import Transformer
from shapely.geometry import LineString, MultiPolygon, Polygon, shape
from shapely.ops import transform


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GEOMETRY = PROJECT_ROOT / "geometry" / "running-line-1m-visual-candidate.geojson"
DEFAULT_OUTPUT = PROJECT_ROOT / "apps" / "Laps" / "Assets" / "AppIcon" / "Laps.icon"

# Saturated park green, not the old mint interior. Canvas fill lives here so
# default / dark / clear / tinted can recolor one object.
DEFAULT_FILL = "srgb:0.14500,0.52000,0.36000,1.00000"
CIRCUIT_SVG_NAME = "circuit.svg"


def load_line(path: Path) -> LineString:
    with path.open("r", encoding="utf-8") as handle:
        collection = json.load(handle)
    for feature in collection["features"]:
        geometry = shape(feature["geometry"])
        if isinstance(geometry, LineString):
            return geometry
    raise ValueError(f"No LineString feature found in {path}")


def transform_geometry(geometry: Any, src_crs: Any, dst_crs: Any) -> Any:
    transformer = Transformer.from_crs(src_crs, dst_crs, always_xy=True)
    return transform(transformer.transform, geometry)


def closed_line(line: LineString) -> LineString:
    coords = list(line.coords)
    if coords[0] != coords[-1]:
        coords.append(coords[0])
    return LineString(coords)


def resample_closed(line: LineString, count: int) -> np.ndarray:
    line = closed_line(line)
    return np.array(
        [line.interpolate(line.length * index / count).coords[0] for index in range(count)],
        dtype=float,
    )


def circular_gaussian(coords: np.ndarray, sigma: float, radius: int) -> np.ndarray:
    offsets = np.arange(-radius, radius + 1, dtype=float)
    weights = np.exp(-(offsets**2) / (2 * sigma**2))
    weights /= weights.sum()
    smoothed = np.zeros_like(coords)
    for offset, weight in zip(offsets.astype(int), weights, strict=True):
        smoothed += np.roll(coords, offset, axis=0) * weight
    return smoothed


def normalize_points(
    coords: np.ndarray,
    canvas: int,
    padding: float,
    rotate_degrees: float,
    optical_offset: tuple[float, float],
) -> np.ndarray:
    coords = coords - coords.mean(axis=0)
    radians = math.radians(rotate_degrees)
    rotation = np.array(
        [
            [math.cos(radians), -math.sin(radians)],
            [math.sin(radians), math.cos(radians)],
        ]
    )
    coords = coords @ rotation.T
    mins = coords.min(axis=0)
    maxs = coords.max(axis=0)
    scale = (canvas - 2 * padding) / max(float((maxs - mins).max()), 1e-9)
    coords = (coords - (mins + maxs) / 2) * scale
    coords[:, 0] += canvas / 2 + optical_offset[0]
    coords[:, 1] = canvas / 2 - coords[:, 1] + optical_offset[1]
    return coords


def ring_polygon(points: np.ndarray, half_width: float) -> Polygon:
    coords = [(float(x), float(y)) for x, y in points]
    if coords[0] != coords[-1]:
        coords.append(coords[0])
    buffered = LineString(coords).buffer(
        half_width,
        cap_style="round",
        join_style="round",
        quad_segs=16,
    )
    if isinstance(buffered, Polygon) and not buffered.is_empty:
        return buffered
    if isinstance(buffered, MultiPolygon) and buffered.geoms:
        return max(buffered.geoms, key=lambda geom: geom.area)
    raise ValueError("Circuit buffer did not produce a ring polygon")


def ring_path(polygon: Polygon) -> str:
    def ring_d(coords: Any) -> str:
        points = list(coords)
        commands = [f"M {points[0][0]:.2f} {points[0][1]:.2f}"]
        commands.extend(f"L {x:.2f} {y:.2f}" for x, y in points[1:])
        commands.append("Z")
        return " ".join(commands)

    if not polygon.interiors:
        raise ValueError("Circuit buffer collapsed the hole")
    parts = [ring_d(polygon.exterior.coords)]
    parts.extend(ring_d(interior.coords) for interior in polygon.interiors)
    return " ".join(parts)


def circuit_svg(path_d: str) -> str:
    return f"""<svg width="1024" height="1024" viewBox="0 0 1024 1024" xmlns="http://www.w3.org/2000/svg">
  <path d="{path_d}" fill="#FFFFFF" fill-rule="evenodd"/>
</svg>
"""


def icon_json(fill: str) -> dict[str, Any]:
    return {
        "fill": {
            "automatic-gradient": fill,
        },
        "groups": [
            {
                "name": "Circuit",
                "shadow": {
                    "kind": "neutral",
                    "opacity": 0.4,
                },
                "specular": True,
                "translucency": {
                    "enabled": True,
                    "value": 0.45,
                },
                "blur-material": None,
                "layers": [
                    {
                        "name": "Measured Loop",
                        "glass": True,
                        "hidden": False,
                        "image-name-specializations": [
                            {"value": CIRCUIT_SVG_NAME},
                        ],
                        "position": {"scale": 1, "translation-in-points": [0, 0]},
                    }
                ],
            }
        ],
        "supported-platforms": {
            "circles": ["watchOS"],
            "squares": "shared",
        },
    }


def write_icon_document(output: Path, path_d: str, fill: str) -> None:
    if output.exists():
        shutil.rmtree(output)
    assets = output / "Assets"
    assets.mkdir(parents=True)
    (assets / CIRCUIT_SVG_NAME).write_text(circuit_svg(path_d), encoding="utf-8")
    (output / "icon.json").write_text(json.dumps(icon_json(fill), indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--geometry", type=Path, default=DEFAULT_GEOMETRY)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--measurement-crs", default="EPSG:32115")
    parser.add_argument("--samples", type=int, default=58)
    parser.add_argument("--ring-samples", type=int, default=160)
    parser.add_argument("--smooth-sigma", type=float, default=1.15)
    parser.add_argument("--smooth-radius", type=int, default=4)
    parser.add_argument("--padding", type=float, default=128)
    parser.add_argument("--rotate-degrees", type=float, default=-1.5)
    parser.add_argument("--offset-x", type=float, default=-2)
    parser.add_argument("--offset-y", type=float, default=-8)
    parser.add_argument("--stroke-width", type=float, default=92)
    parser.add_argument("--fill", default=DEFAULT_FILL)
    args = parser.parse_args()

    line_4326 = load_line(args.geometry)
    line_measure = transform_geometry(line_4326, "EPSG:4326", args.measurement_crs)
    coords = resample_closed(line_measure, args.samples)
    coords = circular_gaussian(coords, args.smooth_sigma, args.smooth_radius)
    smoothed = LineString(np.vstack([coords, coords[0]]))
    dense = np.array(
        [
            smoothed.interpolate(smoothed.length * index / args.ring_samples).coords[0]
            for index in range(args.ring_samples)
        ],
        dtype=float,
    )
    points = normalize_points(
        dense,
        canvas=1024,
        padding=args.padding,
        rotate_degrees=args.rotate_degrees,
        optical_offset=(args.offset_x, args.offset_y),
    )
    polygon = ring_polygon(points, half_width=args.stroke_width / 2)
    path_d = ring_path(polygon)
    write_icon_document(args.output, path_d, fill=args.fill)
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
