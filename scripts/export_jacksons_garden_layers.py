#!/usr/bin/env python3
"""Export reproducible orthoimagery and DEM crops for Jackson's Garden."""

from __future__ import annotations

import argparse
import json
import math
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import rasterio
import yaml
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
WEB_MERCATOR_RADIUS_M = 6_378_137.0
MAX_WEB_MERCATOR_LAT = 85.05112878


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def lonlat_to_web_mercator(lon: float, lat: float) -> tuple[float, float]:
    clamped_lat = max(min(lat, MAX_WEB_MERCATOR_LAT), -MAX_WEB_MERCATOR_LAT)
    lon_rad = math.radians(lon)
    lat_rad = math.radians(clamped_lat)
    x = WEB_MERCATOR_RADIUS_M * lon_rad
    y = WEB_MERCATOR_RADIUS_M * math.log(math.tan((math.pi / 4.0) + (lat_rad / 2.0)))
    return x, y


def fetch_bytes(url: str, params: dict[str, str]) -> bytes:
    request_url = f"{url}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(request_url, headers={"User-Agent": "laps-measurement/0.1"})
    with urllib.request.urlopen(request, timeout=180) as response:
        data = response.read()
        content_type = response.headers.get("content-type", "")
    if content_type.startswith("application/json"):
        payload = json.loads(data.decode("utf-8"))
        raise RuntimeError(f"ArcGIS returned JSON instead of bytes: {payload}")
    return data


def crop_bbox(lat: float, lon: float, radius_m: float) -> list[float]:
    x, y = lonlat_to_web_mercator(lon, lat)
    return [x - radius_m, y - radius_m, x + radius_m, y + radius_m]


def size_for_bbox(bbox: list[float], target_m_per_px: float, max_size_px: int) -> tuple[int, int]:
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    width_px = max(1, int(round(width / target_m_per_px)))
    height_px = max(1, int(round(height / target_m_per_px)))
    largest = max(width_px, height_px)
    if largest > max_size_px:
        scale = max_size_px / largest
        width_px = max(1, int(round(width_px * scale)))
        height_px = max(1, int(round(height_px * scale)))
    return width_px, height_px


def export_ortho(service_url: str, bbox: list[float], size: tuple[int, int], output: Path) -> dict[str, Any]:
    params = {
        "f": "image",
        "bbox": ",".join(f"{value:.6f}" for value in bbox),
        "bboxSR": "3857",
        "imageSR": "3857",
        "size": f"{size[0]},{size[1]}",
        "format": "png32",
        "transparent": "false",
    }
    data = fetch_bytes(f"{service_url.rstrip('/')}/export", params)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)
    return {
        "path": str(output),
        "service_url": service_url,
        "endpoint": f"{service_url.rstrip('/')}/export",
        "params": params,
        "image_size_px": list(size),
    }


def export_dem(service_url: str, bbox: list[float], size: tuple[int, int], output: Path) -> dict[str, Any]:
    params = {
        "f": "image",
        "bbox": ",".join(f"{value:.6f}" for value in bbox),
        "bboxSR": "3857",
        "imageSR": "3857",
        "size": f"{size[0]},{size[1]}",
        "format": "tiff",
        "pixelType": "F32",
        "noData": "-9999",
        "interpolation": "RSP_BilinearInterpolation",
    }
    data = fetch_bytes(f"{service_url.rstrip('/')}/exportImage", params)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)
    return {
        "path": str(output),
        "service_url": service_url,
        "endpoint": f"{service_url.rstrip('/')}/exportImage",
        "params": params,
        "image_size_px": list(size),
    }


def normalize(values: np.ndarray) -> np.ndarray:
    finite = values[np.isfinite(values)]
    if finite.size == 0:
        return np.zeros_like(values, dtype=float)
    low, high = np.percentile(finite, [2, 98])
    if high <= low:
        high = low + 1.0
    return np.clip((values - low) / (high - low), 0.0, 1.0)


def hillshade(elevation: np.ndarray, resolution: float, azimuth_deg: float = 315.0, altitude_deg: float = 45.0) -> np.ndarray:
    gy, gx = np.gradient(elevation, resolution, resolution)
    slope = np.pi / 2.0 - np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    azimuth = math.radians(azimuth_deg)
    altitude = math.radians(altitude_deg)
    shaded = np.sin(altitude) * np.sin(slope) + np.cos(altitude) * np.cos(slope) * np.cos(azimuth - aspect)
    return np.clip((shaded + 1.0) / 2.0, 0.0, 1.0)


def render_dem_products(dem_path: Path, hillshade_path: Path, slope_path: Path) -> dict[str, Any]:
    with rasterio.open(dem_path) as dataset:
        elevation = dataset.read(1).astype(float)
        nodata = dataset.nodata
        if nodata is not None:
            elevation[elevation == nodata] = np.nan
        elevation[elevation <= -9990] = np.nan
        transform = dataset.transform
        resolution = abs(float(transform.a))
        crs = str(dataset.crs)
    finite = elevation[np.isfinite(elevation)]
    filled = elevation.copy()
    filled[~np.isfinite(filled)] = float(np.nanmedian(filled))
    shade = hillshade(filled, resolution)
    relief = normalize(filled)
    dem_rgb = np.dstack(
        [
            0.70 * relief + 0.30 * shade,
            0.64 * relief + 0.36 * shade,
            0.58 * relief + 0.42 * shade,
        ]
    )
    hillshade_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((dem_rgb * 255).astype(np.uint8), mode="RGB").save(hillshade_path)

    gy, gx = np.gradient(filled, resolution, resolution)
    slope = np.hypot(gx, gy)
    cmap = plt.get_cmap("magma")
    rgba = cmap(normalize(slope))
    rgba[..., 3] = np.where(np.isfinite(elevation), 1.0, 0.0)
    slope_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((rgba * 255).astype(np.uint8), mode="RGBA").save(slope_path)

    return {
        "hillshade_png": str(hillshade_path),
        "slope_png": str(slope_path),
        "crs": crs,
        "resolution_m": resolution,
        "elevation_min_m": float(np.min(finite)),
        "elevation_max_m": float(np.max(finite)),
        "elevation_range_m": float(np.max(finite) - np.min(finite)),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=PROJECT_ROOT / "config" / "jacksons-garden.yaml")
    parser.add_argument("--ortho-output", type=Path, default=PROJECT_ROOT / "data" / "interim" / "jacksons-garden" / "ortho-2024.png")
    parser.add_argument("--dem-output", type=Path, default=PROJECT_ROOT / "data" / "interim" / "jacksons-garden" / "latest-dem.tif")
    parser.add_argument("--hillshade-output", type=Path, default=PROJECT_ROOT / "build" / "jacksons-garden-layers" / "latest-dem-hillshade.png")
    parser.add_argument("--slope-output", type=Path, default=PROJECT_ROOT / "build" / "jacksons-garden-layers" / "latest-dem-slope.png")
    parser.add_argument("--metadata", type=Path, default=PROJECT_ROOT / "build" / "jacksons-garden-layers" / "layers.json")
    args = parser.parse_args()

    config = load_yaml(args.config)
    lat = float(config["site"]["center"]["latitude"])
    lon = float(config["site"]["center"]["longitude"])
    crop = config["imagery_crop"]
    radius_m = float(crop["radius_m"])
    bbox = crop_bbox(lat, lon, radius_m)
    max_size = int(crop["max_size_px"])
    ortho_size = size_for_bbox(bbox, float(crop["ortho_target_m_per_px"]), max_size)
    dem_size = size_for_bbox(bbox, float(crop["dem_target_m_per_px"]), max_size)
    sources = config["sources"]

    ortho = export_ortho(sources["nys_orthoimagery"]["service_2024"], bbox, ortho_size, args.ortho_output)
    dem = export_dem(sources["nys_lidar"]["latest_dem_service"], bbox, dem_size, args.dem_output)
    dem_products = render_dem_products(args.dem_output, args.hillshade_output, args.slope_output)
    metadata = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "config": str(args.config),
        "site": {
            "name": config["site"]["name"],
            "latitude": lat,
            "longitude": lon,
        },
        "crop": {
            "radius_m": radius_m,
            "bbox_epsg3857": bbox,
            "width_m": bbox[2] - bbox[0],
            "height_m": bbox[3] - bbox[1],
        },
        "ortho": {
            **ortho,
            "meters_per_pixel": [
                (bbox[2] - bbox[0]) / ortho_size[0],
                (bbox[3] - bbox[1]) / ortho_size[1],
            ],
        },
        "dem": {
            **dem,
            **dem_products,
            "meters_per_pixel": [
                (bbox[2] - bbox[0]) / dem_size[0],
                (bbox[3] - bbox[1]) / dem_size[1],
            ],
        },
    }
    write_json(args.metadata, metadata)
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
