#!/usr/bin/env python3
"""Extract reproducible FEMA 2019 LiDAR layers for Jackson's Garden."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import laspy
import matplotlib.pyplot as plt
import numpy as np
import rasterio
from PIL import Image
from pyproj import CRS, Transformer
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from rasterio.warp import reproject
from scipy import ndimage


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LAYERS = PROJECT_ROOT / "build" / "jacksons-garden-layers" / "layers.json"
DEFAULT_CANDIDATES = PROJECT_ROOT / "geometry" / "jacksons-garden" / "fitbit-loop-candidates.geojson"
DEFAULT_DEM = PROJECT_ROOT / "data" / "raw" / "lidar" / "fema_2019" / "schenectady" / "18TWN865400.tif"
DEFAULT_LAS = PROJECT_ROOT / "data" / "raw" / "lidar" / "fema_2019" / "schenectady" / "18TWN865400.las"
DEFAULT_INTERIM_DIR = PROJECT_ROOT / "data" / "interim" / "jacksons-garden"
DEFAULT_LAYER_DIR = PROJECT_ROOT / "build" / "jacksons-garden-layers"

CLASS_NAMES = {
    0: "created, never classified",
    1: "unclassified",
    2: "ground",
    3: "low vegetation",
    4: "medium vegetation",
    5: "high vegetation",
    6: "building",
    7: "low point/noise",
    9: "water",
    17: "bridge deck",
    18: "high noise",
}


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def horizontal_crs(crs: CRS) -> CRS:
    if crs.is_compound:
        return crs.sub_crs_list[0]
    return crs


def crs_unit_factor_to_meters(crs: Any) -> float:
    parsed = CRS.from_user_input(crs)
    if not parsed.axis_info:
        return 1.0
    return float(parsed.axis_info[0].unit_conversion_factor)


def transform_bbox(bbox: list[float], src_crs: Any, dst_crs: Any) -> tuple[float, float, float, float]:
    transformer = Transformer.from_crs(src_crs, dst_crs, always_xy=True)
    minx, miny, maxx, maxy = bbox
    corners = [
        transformer.transform(minx, miny),
        transformer.transform(minx, maxy),
        transformer.transform(maxx, miny),
        transformer.transform(maxx, maxy),
    ]
    xs = [corner[0] for corner in corners]
    ys = [corner[1] for corner in corners]
    return min(xs), min(ys), max(xs), max(ys)


def normalize(values: np.ndarray, percentiles: tuple[float, float] = (2.0, 98.0)) -> np.ndarray:
    finite = values[np.isfinite(values)]
    if finite.size == 0:
        return np.zeros_like(values, dtype=float)
    low, high = np.percentile(finite, percentiles)
    if high <= low:
        high = low + 1.0
    return np.clip((values - low) / (high - low), 0.0, 1.0)


def fill_nan_nearest(values: np.ndarray, fallback: float = 0.0) -> np.ndarray:
    valid = np.isfinite(values)
    if not np.any(valid):
        return np.full_like(values, fallback, dtype=float)
    indices = ndimage.distance_transform_edt(~valid, return_distances=False, return_indices=True)
    return values[tuple(indices)]


def hillshade(elevation: np.ndarray, resolution: float, azimuth_deg: float = 315.0, altitude_deg: float = 45.0) -> np.ndarray:
    gy, gx = np.gradient(elevation, resolution, resolution)
    slope = np.pi / 2.0 - np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    azimuth = math.radians(azimuth_deg)
    altitude = math.radians(altitude_deg)
    shaded = np.sin(altitude) * np.sin(slope) + np.cos(altitude) * np.cos(slope) * np.cos(azimuth - aspect)
    return np.clip((shaded + 1.0) / 2.0, 0.0, 1.0)


def render_scalar_png(values: np.ndarray, output_path: Path, cmap_name: str, alpha_mask: np.ndarray | None = None) -> None:
    cmap = plt.get_cmap(cmap_name)
    rgba = cmap(normalize(values))
    if alpha_mask is not None:
        rgba[..., 3] = alpha_mask.astype(float)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((rgba * 255).astype(np.uint8), mode="RGBA").save(output_path)


def write_dem_products(
    dem_path: Path,
    bbox_3857: list[float],
    output_tif: Path,
    hillshade_png: Path,
    slope_png: Path,
) -> dict[str, Any]:
    with rasterio.open(dem_path) as dataset:
        source_crs = CRS.from_user_input(dataset.crs)
        source_resolution_m = abs(float(dataset.res[0])) * crs_unit_factor_to_meters(source_crs)
        output_width = max(1, int(round((bbox_3857[2] - bbox_3857[0]) / source_resolution_m)))
        output_height = max(1, int(round((bbox_3857[3] - bbox_3857[1]) / source_resolution_m)))
        output_transform = from_bounds(*bbox_3857, width=output_width, height=output_height)
        output = np.full((output_height, output_width), np.nan, dtype=np.float32)
        reproject(
            source=rasterio.band(dataset, 1),
            destination=output,
            src_transform=dataset.transform,
            src_crs=source_crs,
            src_nodata=dataset.nodata,
            dst_transform=output_transform,
            dst_crs="EPSG:3857",
            dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
        profile = dataset.profile.copy()
        profile.update(
            {
                "driver": "GTiff",
                "height": output_height,
                "width": output_width,
                "count": 1,
                "dtype": "float32",
                "crs": "EPSG:3857",
                "transform": output_transform,
                "nodata": np.nan,
                "compress": "deflate",
                "tiled": True,
            }
        )
        output_tif.parent.mkdir(parents=True, exist_ok=True)
        with rasterio.open(output_tif, "w", **profile) as dst:
            dst.write(output, 1)

    finite = output[np.isfinite(output)]
    filled = fill_nan_nearest(output, fallback=float(np.nanmedian(finite)) if finite.size else 0.0)
    resolution = abs(float(output_transform.a))
    shade = hillshade(filled, resolution)
    relief = normalize(filled)
    rgb = np.dstack(
        [
            0.70 * relief + 0.30 * shade,
            0.64 * relief + 0.36 * shade,
            0.58 * relief + 0.42 * shade,
        ]
    )
    Image.fromarray((rgb * 255).astype(np.uint8), mode="RGB").save(hillshade_png)

    gy, gx = np.gradient(filled, resolution, resolution)
    slope = np.hypot(gx, gy)
    render_scalar_png(slope, slope_png, "magma", alpha_mask=np.isfinite(output))

    return {
        "source_dem": str(dem_path),
        "output_tif": str(output_tif),
        "hillshade_png": str(hillshade_png),
        "slope_png": str(slope_png),
        "source_crs": str(source_crs),
        "crs": "EPSG:3857",
        "shape": [int(output_height), int(output_width)],
        "source_resolution_m": float(source_resolution_m),
        "output_resolution_m": [float(abs(output_transform.a)), float(abs(output_transform.e))],
        "elevation_min_m": float(np.min(finite)) if finite.size else None,
        "elevation_max_m": float(np.max(finite)) if finite.size else None,
        "elevation_range_m": float(np.max(finite) - np.min(finite)) if finite.size else None,
    }


def collect_las_points(las_path: Path, bbox_3857: list[float], chunk_size: int) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    xs: list[np.ndarray] = []
    ys: list[np.ndarray] = []
    zs: list[np.ndarray] = []
    intensities: list[np.ndarray] = []
    classifications: list[np.ndarray] = []
    return_numbers: list[np.ndarray] = []
    numbers_of_returns: list[np.ndarray] = []

    with laspy.open(las_path) as reader:
        header = reader.header
        las_crs = CRS.from_user_input(header.parse_crs())
        las_horizontal_crs = horizontal_crs(las_crs)
        source_bbox = transform_bbox(bbox_3857, "EPSG:3857", las_horizontal_crs)
        to_3857 = Transformer.from_crs(las_horizontal_crs, "EPSG:3857", always_xy=True)
        minx, miny, maxx, maxy = source_bbox
        total_seen = 0
        for points in reader.chunk_iterator(chunk_size):
            total_seen += len(points)
            x = np.asarray(points.x)
            y = np.asarray(points.y)
            bbox_mask = (x >= minx) & (x <= maxx) & (y >= miny) & (y <= maxy)
            if not np.any(bbox_mask):
                continue
            selected = np.flatnonzero(bbox_mask)
            x_3857, y_3857 = to_3857.transform(x[selected], y[selected])
            exact_mask = (
                (x_3857 >= bbox_3857[0])
                & (x_3857 <= bbox_3857[2])
                & (y_3857 >= bbox_3857[1])
                & (y_3857 <= bbox_3857[3])
            )
            if not np.any(exact_mask):
                continue
            selected = selected[exact_mask]
            xs.append(np.asarray(x_3857)[exact_mask])
            ys.append(np.asarray(y_3857)[exact_mask])
            zs.append(np.asarray(points.z)[selected])
            intensities.append(np.asarray(points.intensity)[selected])
            classifications.append(np.asarray(points.classification)[selected])
            return_numbers.append(np.asarray(points.return_number)[selected])
            numbers_of_returns.append(np.asarray(points.number_of_returns)[selected])

    if not xs:
        raise RuntimeError("No LAS points intersected the viewer crop bbox")

    arrays = {
        "x_3857": np.concatenate(xs),
        "y_3857": np.concatenate(ys),
        "z": np.concatenate(zs),
        "intensity": np.concatenate(intensities),
        "classification": np.concatenate(classifications),
        "return_number": np.concatenate(return_numbers),
        "number_of_returns": np.concatenate(numbers_of_returns),
    }
    metadata = {
        "source_las": str(las_path),
        "las_crs": str(las_crs),
        "las_horizontal_crs": str(las_horizontal_crs),
        "point_format": str(header.point_format),
        "version": str(header.version),
        "scale": [float(value) for value in header.scales],
        "offset": [float(value) for value in header.offsets],
        "tile_point_count": int(header.point_count),
        "total_points_seen": int(total_seen),
        "tile_bounds": {
            "xmin": float(header.mins[0]),
            "ymin": float(header.mins[1]),
            "zmin": float(header.mins[2]),
            "xmax": float(header.maxs[0]),
            "ymax": float(header.maxs[1]),
            "zmax": float(header.maxs[2]),
        },
    }
    return arrays, metadata


def grid_indices(x: np.ndarray, y: np.ndarray, bounds: list[float], resolution: float) -> tuple[np.ndarray, np.ndarray, np.ndarray, int, int]:
    left, bottom, right, top = bounds
    width = int(math.ceil((right - left) / resolution))
    height = int(math.ceil((top - bottom) / resolution))
    col = np.floor((x - left) / resolution).astype(int)
    row = np.floor((top - y) / resolution).astype(int)
    valid = (row >= 0) & (row < height) & (col >= 0) & (col < width)
    return row[valid], col[valid], valid, height, width


def count_grid(x: np.ndarray, y: np.ndarray, bounds: list[float], resolution: float) -> np.ndarray:
    row, col, _valid, height, width = grid_indices(x, y, bounds, resolution)
    grid = np.zeros((height, width), dtype=float)
    np.add.at(grid, (row, col), 1.0)
    return grid


def mean_grid(x: np.ndarray, y: np.ndarray, values: np.ndarray, bounds: list[float], resolution: float) -> np.ndarray:
    row, col, valid, height, width = grid_indices(x, y, bounds, resolution)
    selected = values[valid].astype(float)
    sums = np.zeros((height, width), dtype=float)
    counts = np.zeros((height, width), dtype=float)
    np.add.at(sums, (row, col), selected)
    np.add.at(counts, (row, col), 1.0)
    grid = sums / np.maximum(counts, 1.0)
    grid[counts == 0] = np.nan
    return grid


def min_grid(x: np.ndarray, y: np.ndarray, values: np.ndarray, bounds: list[float], resolution: float) -> np.ndarray:
    row, col, valid, height, width = grid_indices(x, y, bounds, resolution)
    selected = values[valid].astype(float)
    grid = np.full((height, width), np.inf, dtype=float)
    np.minimum.at(grid, (row, col), selected)
    grid[np.isinf(grid)] = np.nan
    return grid


def render_las_products(
    arrays: dict[str, np.ndarray],
    bbox_3857: list[float],
    output_npz: Path,
    layer_dir: Path,
    grid_resolution_m: float,
    local_trend_m: float,
) -> dict[str, Any]:
    x = arrays["x_3857"]
    y = arrays["y_3857"]
    z = arrays["z"]
    intensity = arrays["intensity"].astype(float)
    classification = arrays["classification"].astype(int)

    output_npz.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(output_npz, **arrays, bbox_3857=np.asarray(bbox_3857), grid_resolution_m=grid_resolution_m)

    ground_mask = classification == 2
    ground_source = "classification 2 ground" if int(np.count_nonzero(ground_mask)) >= 20 else "all returns"
    elevation_x = x[ground_mask] if ground_source.startswith("classification") else x
    elevation_y = y[ground_mask] if ground_source.startswith("classification") else y
    elevation_z = z[ground_mask] if ground_source.startswith("classification") else z

    density = count_grid(x, y, bbox_3857, grid_resolution_m) / (grid_resolution_m**2)
    intensity_mean = mean_grid(x, y, intensity, bbox_3857, grid_resolution_m)
    elevation_min = min_grid(elevation_x, elevation_y, elevation_z, bbox_3857, grid_resolution_m)
    finite_elevation = elevation_min[np.isfinite(elevation_min)]
    fallback = float(np.nanmedian(finite_elevation)) if finite_elevation.size else 0.0
    elevation_filled = fill_nan_nearest(elevation_min, fallback=fallback)
    trend_sigma = max(local_trend_m / grid_resolution_m, 1.0)
    local_relief = elevation_filled - ndimage.gaussian_filter(elevation_filled, sigma=trend_sigma)
    gy, gx = np.gradient(elevation_filled, grid_resolution_m, grid_resolution_m)
    elevation_gradient = np.hypot(gx, gy)
    observed = np.isfinite(elevation_min)

    layer_dir.mkdir(parents=True, exist_ok=True)
    density_png = layer_dir / "fema-2019-las-density.png"
    intensity_png = layer_dir / "fema-2019-las-intensity.png"
    relief_png = layer_dir / "fema-2019-las-local-relief.png"
    elevation_png = layer_dir / "fema-2019-las-ground-elevation.png"
    gradient_png = layer_dir / "fema-2019-las-elevation-gradient.png"
    diagnostic_png = layer_dir / "fema-2019-las-diagnostic.png"

    render_scalar_png(np.sqrt(density), density_png, "viridis")
    render_scalar_png(intensity_mean, intensity_png, "gray", alpha_mask=np.isfinite(intensity_mean))
    render_scalar_png(local_relief, relief_png, "RdBu_r", alpha_mask=observed)
    shade = hillshade(elevation_filled, grid_resolution_m)
    elevation_rgb = np.dstack(
        [
            0.65 * normalize(elevation_filled) + 0.35 * shade,
            0.58 * normalize(elevation_filled) + 0.42 * shade,
            0.50 * normalize(elevation_filled) + 0.50 * shade,
        ]
    )
    Image.fromarray((elevation_rgb * 255).astype(np.uint8), mode="RGB").save(elevation_png)
    render_scalar_png(elevation_gradient, gradient_png, "magma", alpha_mask=observed)

    fig, axes = plt.subplots(2, 2, figsize=(10, 10), dpi=180)
    axes = axes.ravel()
    axes[0].imshow(np.sqrt(density), cmap="viridis")
    axes[0].set_title("all-return density")
    axes[1].imshow(elevation_rgb)
    axes[1].set_title(f"lowest elevation ({ground_source})")
    axes[2].imshow(local_relief, cmap="RdBu_r", vmin=-0.25, vmax=0.25)
    axes[2].set_title(f"local relief after {local_trend_m:g} m trend removal")
    axes[3].imshow(normalize(intensity_mean), cmap="gray")
    axes[3].set_title("mean LAS intensity")
    for ax in axes:
        ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(diagnostic_png, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)

    class_counter = Counter(int(value) for value in classification)
    point_count = int(x.size)
    ground_count = int(np.count_nonzero(ground_mask))
    crop_area_m2 = float((bbox_3857[2] - bbox_3857[0]) * (bbox_3857[3] - bbox_3857[1]))
    return {
        "output_npz": str(output_npz),
        "density_png": str(density_png),
        "intensity_png": str(intensity_png),
        "local_relief_png": str(relief_png),
        "ground_elevation_png": str(elevation_png),
        "elevation_gradient_png": str(gradient_png),
        "diagnostic_png": str(diagnostic_png),
        "grid_resolution_m": float(grid_resolution_m),
        "local_trend_m": float(local_trend_m),
        "ground_source": ground_source,
        "filled_elevation_cell_fraction": float(finite_elevation.size / elevation_min.size),
        "elevation_min_m": float(np.min(finite_elevation)) if finite_elevation.size else None,
        "elevation_max_m": float(np.max(finite_elevation)) if finite_elevation.size else None,
        "elevation_range_m": float(np.max(finite_elevation) - np.min(finite_elevation)) if finite_elevation.size else None,
        "points": {
            "count": point_count,
            "density_per_m2_web_mercator": float(point_count / crop_area_m2),
            "mean_spacing_m_web_mercator": float(math.sqrt(crop_area_m2 / point_count)),
            "ground_count": ground_count,
            "ground_density_per_m2_web_mercator": float(ground_count / crop_area_m2),
            "ground_mean_spacing_m_web_mercator": float(math.sqrt(crop_area_m2 / ground_count)) if ground_count else None,
            "classification_counts": {
                f"{class_id}: {CLASS_NAMES.get(class_id, 'unknown')}": int(count)
                for class_id, count in sorted(class_counter.items())
            },
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--layers", type=Path, default=DEFAULT_LAYERS)
    parser.add_argument("--candidates", type=Path, default=DEFAULT_CANDIDATES)
    parser.add_argument("--dem", type=Path, default=DEFAULT_DEM)
    parser.add_argument("--las", type=Path, default=DEFAULT_LAS)
    parser.add_argument("--interim-dir", type=Path, default=DEFAULT_INTERIM_DIR)
    parser.add_argument("--layer-dir", type=Path, default=DEFAULT_LAYER_DIR)
    parser.add_argument("--grid-resolution-m", type=float, default=0.5)
    parser.add_argument("--local-trend-m", type=float, default=3.0)
    parser.add_argument("--chunk-size", type=int, default=1_000_000)
    parser.add_argument("--metadata", type=Path, default=DEFAULT_LAYER_DIR / "fema-2019-lidar.json")
    args = parser.parse_args()

    layers = load_json(args.layers)
    bbox_3857 = layers["crop"]["bbox_epsg3857"]
    dem_info = write_dem_products(
        args.dem,
        bbox_3857,
        args.interim_dir / "fema-2019-dem-crop.tif",
        args.layer_dir / "fema-2019-dem-hillshade.png",
        args.layer_dir / "fema-2019-dem-slope.png",
    )
    arrays, las_metadata = collect_las_points(args.las, bbox_3857, args.chunk_size)
    las_info = render_las_products(
        arrays,
        bbox_3857,
        args.interim_dir / "fema-2019-las-crop.npz",
        args.layer_dir,
        args.grid_resolution_m,
        args.local_trend_m,
    )

    metadata = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "layers": str(args.layers),
        "candidates": str(args.candidates),
        "bbox_epsg3857": bbox_3857,
        "source": {
            "collection": "FEMA 2019",
            "tile": "18TWN865400",
            "las_direct_download": "https://gisdata.ny.gov/elevation/LIDAR/FEMA_2019/Schenectady/18TWN865400.las",
            "dem_direct_download": "https://gisdata.ny.gov/elevation/DEM/FEMA_2019_DEM/Schenectady/18TWN865400.tif",
            "las_index_layer": "https://elevation.its.ny.gov/arcgis/rest/services/LAS_Indexes/FeatureServer/7",
            "dem_index_layer": "https://elevation.its.ny.gov/arcgis/rest/services/Dem_Indexes/FeatureServer/2",
            "nominal_point_spacing_m": 0.7,
            "dem_resolution_m": 1.0,
        },
        "dem": dem_info,
        "las": {
            **las_metadata,
            **las_info,
        },
        "assessment": (
            "FEMA 2019 LAS is the useful high-resolution LiDAR source for this site. "
            "The 1 m DEM is useful for terrain context, while the point cloud supplies "
            "denser local relief, intensity, and point-density layers for visual review."
        ),
    }
    write_json(args.metadata, metadata)
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
