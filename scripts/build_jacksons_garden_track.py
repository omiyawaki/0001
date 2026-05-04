#!/usr/bin/env python3
"""Build Jackson's Garden loop candidates from repeated Fitbit GPS laps."""

from __future__ import annotations

import argparse
import csv
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import yaml
from pyproj import CRS, Transformer
from scipy.ndimage import gaussian_filter1d


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "jacksons-garden.yaml"
DEFAULT_GEOMETRY_DIR = PROJECT_ROOT / "geometry" / "jacksons-garden"
DEFAULT_BUILD_DIR = PROJECT_ROOT / "build" / "fitbit-jacksons-garden"


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def iso_z(value: datetime) -> str:
    return value.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def local_crs(center_lat: float, center_lon: float) -> CRS:
    return CRS.from_proj4(
        f"+proj=aeqd +lat_0={center_lat:.12f} +lon_0={center_lon:.12f} +datum=WGS84 +units=m +no_defs"
    )


def load_gps_points(path: Path, transformer: Transformer) -> list[dict[str, Any]]:
    points: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            key = (row["timestamp"], row["latitude"], row["longitude"])
            if key in seen:
                continue
            seen.add(key)
            lon = float(row["longitude"])
            lat = float(row["latitude"])
            x, y = transformer.transform(lon, lat)
            points.append(
                {
                    "time": parse_timestamp(row["timestamp"]),
                    "lat": lat,
                    "lon": lon,
                    "altitude_m": float(row["altitude"]),
                    "source": row.get("data source"),
                    "x": x,
                    "y": y,
                }
            )
    return points


def unwrap_angles(angles: np.ndarray) -> np.ndarray:
    unwrapped = [float(angles[0])]
    for angle in angles[1:]:
        delta = (float(angle) - unwrapped[-1] + math.pi) % (2.0 * math.pi) - math.pi
        unwrapped.append(unwrapped[-1] + delta)
    return np.array(unwrapped)


def find_crossings(points_xy: np.ndarray, times: list[datetime], center_xy: np.ndarray) -> list[dict[str, Any]]:
    relative = points_xy - center_xy
    angles = np.arctan2(relative[:, 1], relative[:, 0])
    unwrapped = unwrap_angles(angles)
    direction = 1.0 if unwrapped[-1] >= unwrapped[0] else -1.0
    oriented = direction * unwrapped
    target = math.ceil(float(oriented[0]) / (2.0 * math.pi)) * 2.0 * math.pi
    if target <= oriented[0] + 1e-9:
        target += 2.0 * math.pi

    out: list[dict[str, Any]] = []
    for index in range(1, len(oriented)):
        while oriented[index - 1] <= target <= oriented[index]:
            span = oriented[index] - oriented[index - 1]
            fraction = 0.0 if abs(span) < 1e-12 else (target - oriented[index - 1]) / span
            time = times[index - 1] + (times[index] - times[index - 1]) * float(fraction)
            xy = points_xy[index - 1] + (points_xy[index] - points_xy[index - 1]) * fraction
            out.append(
                {
                    "before_index": index - 1,
                    "after_index": index,
                    "fraction": float(fraction),
                    "target": float(target),
                    "time": time,
                    "xy": xy,
                }
            )
            target += 2.0 * math.pi
    return out


def polyline_length(points_xy: np.ndarray) -> float:
    if len(points_xy) < 2:
        return 0.0
    return float(np.hypot(np.diff(points_xy[:, 0]), np.diff(points_xy[:, 1])).sum())


def closed_length(points_xy: np.ndarray) -> float:
    return polyline_length(np.vstack([points_xy, points_xy[0]]))


def resample_complete_laps(
    points_xy: np.ndarray,
    crossings: list[dict[str, Any]],
    samples_per_lap: int,
) -> tuple[np.ndarray, list[np.ndarray], list[dict[str, Any]]]:
    resampled_laps: list[np.ndarray] = []
    raw_laps: list[np.ndarray] = []
    stats: list[dict[str, Any]] = []
    for lap_index, (start, end) in enumerate(zip(crossings[:-1], crossings[1:], strict=True), start=1):
        start_index = int(start["after_index"])
        end_index = int(end["before_index"])
        lap_points = [start["xy"]]
        lap_points.extend(points_xy[start_index : end_index + 1])
        lap_points.append(end["xy"])
        lap_array = np.array(lap_points)
        deltas = np.hypot(np.diff(lap_array[:, 0]), np.diff(lap_array[:, 1]))
        cumulative = np.r_[0.0, np.cumsum(deltas)]
        lap_length = float(cumulative[-1])
        if lap_length < 150:
            continue
        grid = np.linspace(0.0, lap_length, samples_per_lap, endpoint=False)
        xs = np.interp(grid, cumulative, lap_array[:, 0])
        ys = np.interp(grid, cumulative, lap_array[:, 1])
        raw_laps.append(lap_array)
        resampled_laps.append(np.c_[xs, ys])
        stats.append(
            {
                "lap_index": lap_index,
                "length_m": lap_length,
                "duration_s": (end["time"] - start["time"]).total_seconds(),
                "start_time_utc": iso_z(start["time"]),
                "end_time_utc": iso_z(end["time"]),
            }
        )
    return np.stack(resampled_laps), raw_laps, stats


def lonlat_coordinates(points_xy: np.ndarray, transformer: Transformer, close: bool = False) -> list[list[float]]:
    coords = [list(transformer.transform(float(x), float(y))) for x, y in points_xy]
    if close and coords:
        coords.append(coords[0])
    return coords


def line_feature(
    feature_id: str,
    points_xy: np.ndarray,
    transformer: Transformer,
    properties: dict[str, Any],
    *,
    close: bool = False,
) -> dict[str, Any]:
    return {
        "type": "Feature",
        "id": feature_id,
        "properties": properties,
        "geometry": {"type": "LineString", "coordinates": lonlat_coordinates(points_xy, transformer, close=close)},
    }


def point_feature(feature_id: str, xy: np.ndarray, transformer: Transformer, properties: dict[str, Any]) -> dict[str, Any]:
    lon, lat = transformer.transform(float(xy[0]), float(xy[1]))
    return {
        "type": "Feature",
        "id": feature_id,
        "properties": properties,
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
    }


def write_geojson(path: Path, features: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, indent=2) + "\n",
        encoding="utf-8",
    )


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def smoothed(points_xy: np.ndarray, sigma: float) -> np.ndarray:
    if sigma <= 0:
        return points_xy.copy()
    return np.c_[
        gaussian_filter1d(points_xy[:, 0], sigma=sigma, mode="wrap"),
        gaussian_filter1d(points_xy[:, 1], sigma=sigma, mode="wrap"),
    ]


def write_plot(path: Path, points_xy: np.ndarray, raw_laps: list[np.ndarray], candidates: dict[str, np.ndarray], center_xy: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 8), dpi=160)
    ax.plot(points_xy[:, 0], points_xy[:, 1], color="#6aa6ff", linewidth=0.8, alpha=0.22, label="raw GPS trace")
    for lap in raw_laps:
        ax.plot(lap[:, 0], lap[:, 1], color="#ffffff", linewidth=0.35, alpha=0.12)
    for label, curve in candidates.items():
        closed = np.vstack([curve, curve[0]])
        color = "#ffca3a" if label == "median_smoothed" else "#2dd4bf"
        width = 2.4 if label == "median_smoothed" else 1.2
        alpha = 0.95 if label == "median_smoothed" else 0.55
        ax.plot(closed[:, 0], closed[:, 1], color=color, linewidth=width, alpha=alpha, label=label.replace("_", " "))
    ax.scatter([center_xy[0]], [center_xy[1]], s=22, color="#f72585", label="phase center")
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("meters east of supplied coordinate")
    ax.set_ylabel("meters north of supplied coordinate")
    ax.set_title("Jackson's Garden Loop from Fitbit GPS")
    ax.grid(True, color="#d0d7de", linewidth=0.6, alpha=0.65)
    ax.legend(loc="upper right")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--geometry-dir", type=Path, default=DEFAULT_GEOMETRY_DIR)
    parser.add_argument("--build-dir", type=Path, default=DEFAULT_BUILD_DIR)
    parser.add_argument("--samples-per-lap", type=int, default=240)
    parser.add_argument("--smooth-sigma", type=float, default=1.0)
    args = parser.parse_args()

    config = load_yaml(args.config)
    center_lat = float(config["site"]["center"]["latitude"])
    center_lon = float(config["site"]["center"]["longitude"])
    fitbit = config["fitbit"]
    fitbit_dir = Path(fitbit["takeout_dir"]).expanduser()
    gps_path = fitbit_dir / fitbit["gps_file"]
    source_date = str(fitbit["source_date"])

    measurement_crs = local_crs(center_lat, center_lon)
    to_measurement = Transformer.from_crs("EPSG:4326", measurement_crs, always_xy=True)
    to_wgs84 = Transformer.from_crs(measurement_crs, "EPSG:4326", always_xy=True)
    points = load_gps_points(gps_path, to_measurement)
    if len(points) < 10:
        raise RuntimeError(f"Not enough GPS points in {gps_path}")

    times = [point["time"] for point in points]
    points_xy = np.array([(point["x"], point["y"]) for point in points])
    phase_center_xy = np.median(points_xy, axis=0)
    crossings = find_crossings(points_xy, times, phase_center_xy)
    if len(crossings) < 2:
        raise RuntimeError("Could not identify complete loop crossings")

    lap_stack, raw_laps, lap_stats = resample_complete_laps(points_xy, crossings, args.samples_per_lap)
    median_curve = np.median(lap_stack, axis=0)
    mean_curve = np.mean(lap_stack, axis=0)
    candidates = {
        "median_unsmoothed": median_curve,
        "median_smoothed": smoothed(median_curve, args.smooth_sigma),
        "mean_unsmoothed": mean_curve,
        "mean_smoothed": smoothed(mean_curve, args.smooth_sigma),
    }
    selected_id = "median_smoothed"
    selected_curve = candidates[selected_id]

    raw_distance_m = polyline_length(points_xy)
    complete_start = crossings[0]["time"]
    complete_end = crossings[-1]["time"]
    phase_center_lon, phase_center_lat = to_wgs84.transform(float(phase_center_xy[0]), float(phase_center_xy[1]))
    selected_length_m = closed_length(selected_curve)
    selected_source = "Fitbit GPS median of 32 complete laps, circular smoothing sigma=1 sample"
    base_props = {
        "track_id": "jacksons_garden_loop",
        "name": "Jackson's Garden Loop",
        "source_date": source_date,
        "source_file": str(gps_path),
        "provided_center_lat": center_lat,
        "provided_center_lon": center_lon,
        "phase_center_lat": phase_center_lat,
        "phase_center_lon": phase_center_lon,
    }

    raw_track_path = args.geometry_dir / "fitbit-raw-track.geojson"
    complete_laps_path = args.geometry_dir / "fitbit-complete-laps.geojson"
    candidates_path = args.geometry_dir / "fitbit-loop-candidates.geojson"
    summary_path = args.build_dir / "jacksons-garden-summary.json"
    plot_path = args.build_dir / "jacksons-garden-fitbit-derived-loop.png"

    write_geojson(
        raw_track_path,
        [
            line_feature(
                "fitbit_raw_track_2026_04_17",
                points_xy,
                to_wgs84,
                {
                    **base_props,
                    "kind": "raw_gps_track",
                    "point_count": len(points),
                    "start_time_utc": iso_z(times[0]),
                    "end_time_utc": iso_z(times[-1]),
                    "elapsed_s": (times[-1] - times[0]).total_seconds(),
                    "raw_distance_m": raw_distance_m,
                },
            )
        ],
    )
    write_geojson(
        complete_laps_path,
        [
            line_feature(
                f"complete_lap_{stat['lap_index']:02d}",
                lap,
                to_wgs84,
                {
                    **base_props,
                    "kind": "complete_lap_raw_segment",
                    **stat,
                },
            )
            for lap, stat in zip(raw_laps, lap_stats, strict=True)
        ],
    )
    candidate_features: list[dict[str, Any]] = []
    for candidate_id, curve in candidates.items():
        length_m = closed_length(curve)
        candidate_features.append(
            line_feature(
                candidate_id,
                curve,
                to_wgs84,
                {
                    **base_props,
                    "kind": "fitbit_loop_candidate",
                    "candidate_id": candidate_id,
                    "selected": candidate_id == selected_id,
                    "length_m": length_m,
                    "samples_per_lap": args.samples_per_lap,
                    "smooth_sigma_samples": args.smooth_sigma if "smoothed" in candidate_id else 0,
                    "method": "median stack" if candidate_id.startswith("median") else "mean stack",
                },
                close=True,
            )
        )
    candidate_features.append(
        point_feature(
            "phase_center",
            phase_center_xy,
            to_wgs84,
            {
                **base_props,
                "kind": "phase_center",
                "method": "median x/y of unique Fitbit GPS points, used only for angular lap segmentation",
            },
        )
    )
    write_geojson(candidates_path, candidate_features)

    lap_lengths = np.array([stat["length_m"] for stat in lap_stats], dtype=float)
    lap_durations = np.array([stat["duration_s"] for stat in lap_stats], dtype=float)
    candidate_lengths = {candidate_id: closed_length(curve) for candidate_id, curve in candidates.items()}
    summary = {
        **base_props,
        "selected_candidate": selected_id,
        "selected_source": selected_source,
        "selected_length_m": selected_length_m,
        "selected_length_mi": selected_length_m / 1609.344,
        "gps_point_count": len(points),
        "first_gps_time_utc": iso_z(times[0]),
        "last_gps_time_utc": iso_z(times[-1]),
        "raw_gps_distance_m": raw_distance_m,
        "crossing_count": len(crossings),
        "complete_laps": len(raw_laps),
        "complete_lap_start_time_utc": iso_z(complete_start),
        "complete_lap_end_time_utc": iso_z(complete_end),
        "complete_lap_elapsed_s": (complete_end - complete_start).total_seconds(),
        "median_raw_lap_length_m": float(np.median(lap_lengths)),
        "mean_raw_lap_length_m": float(np.mean(lap_lengths)),
        "std_raw_lap_length_m": float(np.std(lap_lengths)),
        "min_raw_lap_length_m": float(np.min(lap_lengths)),
        "max_raw_lap_length_m": float(np.max(lap_lengths)),
        "median_lap_duration_s": float(np.median(lap_durations)),
        "mean_lap_duration_s": float(np.mean(lap_durations)),
        "min_lap_duration_s": float(np.min(lap_durations)),
        "max_lap_duration_s": float(np.max(lap_durations)),
        "candidate_lengths_m": candidate_lengths,
        "method_notes": [
            "The daily Fitbit GPS file contains duplicate rows from Fitbit App and Pixel Watch; exact duplicate timestamp/lat/lon rows are collapsed.",
            "A phase center is computed from the median local x/y coordinate of all unique GPS points.",
            "Complete laps are split at successive crossings of the same angular ray around that phase center.",
            "Each complete raw lap is resampled to equal fractional arclength, then median-stacked sample by sample.",
            "The selected candidate is the median stack with light circular Gaussian smoothing to reduce GPS jitter while preserving the repeated loop shape.",
        ],
        "outputs": {
            "raw_track_geojson": str(raw_track_path),
            "complete_laps_geojson": str(complete_laps_path),
            "candidates_geojson": str(candidates_path),
            "summary_json": str(summary_path),
            "plot_png": str(plot_path),
        },
    }
    write_json(summary_path, summary)
    write_plot(plot_path, points_xy, raw_laps, candidates, phase_center_xy)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
