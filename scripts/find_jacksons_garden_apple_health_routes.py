#!/usr/bin/env python3
"""Find Apple Health workout routes that pass near Jackson's Garden."""

from __future__ import annotations

import argparse
import csv
import json
import math
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pyproj import CRS, Transformer
from shapely.geometry import LineString, Point, shape
from shapely.ops import transform


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EXPORT_DIR = PROJECT_ROOT / "data" / "raw" / "apple_health" / "export_2026-05-03" / "apple_health_export"
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "jacksons-garden.yaml"
DEFAULT_LOOP_GEOJSON = PROJECT_ROOT / "geometry" / "jacksons-garden" / "fitbit-loop-candidates.geojson"
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "build" / "apple-health"
METERS_PER_MILE = 1609.344
GPX_NS = {"gpx": "http://www.topografix.com/GPX/1/1"}


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_yaml(path: Path) -> dict[str, Any]:
    import yaml

    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    keys: list[str] = []
    for row in rows:
        for key, value in row.items():
            if key not in keys and not isinstance(value, (dict, list)):
                keys.append(key)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in keys})


def parse_health_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S %z")


def parse_gpx_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value)


def iso(value: datetime | None) -> str | None:
    return value.astimezone(timezone.utc).isoformat() if value is not None else None


def zoned_iso(value: datetime | None, timezone_name: str | None) -> str | None:
    if value is None:
        return None
    if not timezone_name:
        return value.isoformat()
    try:
        return value.astimezone(ZoneInfo(timezone_name)).isoformat()
    except ZoneInfoNotFoundError:
        return value.isoformat()


def convert_distance_to_meters(value: str | None, unit: str | None) -> float | None:
    if value is None:
        return None
    number = float(value)
    if unit == "mi":
        return number * METERS_PER_MILE
    if unit == "km":
        return number * 1000.0
    if unit == "m":
        return number
    return number


def local_crs(config: dict[str, Any]) -> CRS:
    proj4 = config["measurement"]["crs"]["local_azimuthal_equidistant"]
    return CRS.from_proj4(" ".join(proj4.split()))


def transform_geometry(geometry: Any, src_crs: Any, dst_crs: Any) -> Any:
    transformer = Transformer.from_crs(src_crs, dst_crs, always_xy=True)
    return transform(transformer.transform, geometry)


def selected_loop(path: Path, measurement_crs: CRS) -> tuple[LineString, float, str]:
    collection = load_json(path)
    selected = None
    for feature in collection["features"]:
        props = feature.get("properties", {})
        if props.get("selected") is True and feature["geometry"]["type"] == "LineString":
            selected = feature
            break
    if selected is None:
        raise RuntimeError(f"No selected LineString feature found in {path}")
    line_4326 = shape(selected["geometry"])
    line_measure = transform_geometry(line_4326, "EPSG:4326", measurement_crs)
    props = selected.get("properties", {})
    length_m = float(props.get("length_m") or line_measure.length)
    return line_measure, length_m, str(props.get("candidate_id", selected.get("id", "selected")))


def parse_workouts(export_xml: Path) -> dict[str, dict[str, Any]]:
    route_to_workout: dict[str, dict[str, Any]] = {}
    workout_counts: dict[str, int] = {}
    for _event, elem in ET.iterparse(export_xml, events=("end",)):
        if elem.tag != "Workout":
            continue
        attrs = dict(elem.attrib)
        activity = attrs.get("workoutActivityType", "")
        workout_counts[activity] = workout_counts.get(activity, 0) + 1
        route_paths = [node.attrib.get("path", "").lstrip("/") for node in elem.iter("FileReference") if node.attrib.get("path")]
        if route_paths:
            stats_distance_m = None
            metadata: dict[str, str] = {}
            for child in elem:
                if child.tag == "WorkoutStatistics" and child.attrib.get("type") == "HKQuantityTypeIdentifierDistanceWalkingRunning":
                    stats_distance_m = convert_distance_to_meters(child.attrib.get("sum"), child.attrib.get("unit"))
                elif child.tag == "MetadataEntry":
                    key = child.attrib.get("key")
                    value = child.attrib.get("value")
                    if key and value is not None:
                        metadata[key] = value
            workout = {
                "workout_activity_type": activity,
                "source_name": attrs.get("sourceName"),
                "source_version": attrs.get("sourceVersion"),
                "start": iso(parse_health_datetime(attrs.get("startDate"))),
                "end": iso(parse_health_datetime(attrs.get("endDate"))),
                "duration_min": float(attrs["duration"]) if attrs.get("duration") else None,
                "duration_unit": attrs.get("durationUnit"),
                "total_distance_m": convert_distance_to_meters(attrs.get("totalDistance"), attrs.get("totalDistanceUnit")),
                "distance_walking_running_m": stats_distance_m,
                "timezone": metadata.get("HKTimeZone"),
            }
            for route_path in route_paths:
                route_to_workout[route_path] = workout
        elem.clear()
    route_to_workout["__workout_counts__"] = workout_counts
    return route_to_workout


def route_name(path: Path, export_dir: Path) -> str:
    return str(path.relative_to(export_dir))


def parse_gpx_points(path: Path, measurement_crs: CRS) -> list[dict[str, Any]]:
    root = ET.parse(path).getroot()
    transformer = Transformer.from_crs("EPSG:4326", measurement_crs, always_xy=True)
    rows: list[dict[str, Any]] = []
    for trkpt in root.findall(".//gpx:trkpt", GPX_NS):
        lon = float(trkpt.attrib["lon"])
        lat = float(trkpt.attrib["lat"])
        x, y = transformer.transform(lon, lat)
        time_node = trkpt.find("gpx:time", GPX_NS)
        time = parse_gpx_datetime(time_node.text if time_node is not None else None)
        speed = None
        hacc = None
        for child in trkpt:
            if child.tag.rsplit("}", 1)[-1] != "extensions":
                continue
            for ext in child:
                name = ext.tag.rsplit("}", 1)[-1]
                if ext.text is None:
                    continue
                if name == "speed":
                    speed = float(ext.text)
                elif name == "hAcc":
                    hacc = float(ext.text)
        if time is not None:
            rows.append({"lon": lon, "lat": lat, "x": x, "y": y, "time": time, "speed": speed, "hacc": hacc})
    return rows


def polyline_length(points: list[dict[str, Any]]) -> float:
    if len(points) < 2:
        return 0.0
    total = 0.0
    for before, after in zip(points[:-1], points[1:], strict=True):
        total += math.hypot(after["x"] - before["x"], after["y"] - before["y"])
    return total


def near_segments(points: list[dict[str, Any]], near_flags: list[bool], max_gap_points: int, max_gap_seconds: float) -> list[tuple[int, int]]:
    near_indexes = [index for index, flag in enumerate(near_flags) if flag]
    if not near_indexes:
        return []
    segments: list[tuple[int, int]] = []
    start = near_indexes[0]
    previous = near_indexes[0]
    for index in near_indexes[1:]:
        time_gap = (points[index]["time"] - points[previous]["time"]).total_seconds()
        if index - previous > max_gap_points or time_gap > max_gap_seconds:
            segments.append((start, previous))
            start = index
        previous = index
    segments.append((start, previous))
    return segments


def segment_score(points: list[dict[str, Any]], start: int, end: int) -> float:
    duration = max(0.0, (points[end]["time"] - points[start]["time"]).total_seconds())
    return duration * max(1, end - start + 1)


def circular_delta(current: float, previous: float, period: float) -> float:
    return ((current - previous + 0.5 * period) % period) - 0.5 * period


def median(values: list[float]) -> float | None:
    if not values:
        return None
    sorted_values = sorted(values)
    mid = len(sorted_values) // 2
    if len(sorted_values) % 2:
        return sorted_values[mid]
    return 0.5 * (sorted_values[mid - 1] + sorted_values[mid])


def analyze_route(
    route_file: Path,
    route_path: str,
    workout: dict[str, Any],
    measurement_crs: CRS,
    loop_line: LineString,
    loop_length_m: float,
    near_threshold_m: float,
    candidate_threshold_m: float,
    max_gap_points: int,
    max_gap_seconds: float,
    completion_tolerance_laps: float,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    points = parse_gpx_points(route_file, measurement_crs)
    base = {
        "route_path": route_path,
        "file_name": route_file.name,
        "workout_activity_type": workout.get("workout_activity_type"),
        "workout_start": workout.get("start"),
        "workout_end": workout.get("end"),
        "workout_duration_min": workout.get("duration_min"),
        "workout_distance_m": workout.get("total_distance_m") or workout.get("distance_walking_running_m"),
        "source_name": workout.get("source_name"),
        "timezone": workout.get("timezone"),
        "point_count": len(points),
    }
    if len(points) < 2:
        return {**base, "error": "not enough timestamped GPX points"}, None

    distances = [float(loop_line.distance(Point(point["x"], point["y"]))) for point in points]
    stations = [float(loop_line.project(Point(point["x"], point["y"]))) for point in points]
    route_length_m = polyline_length(points)
    times = [point["time"] for point in points]
    near_20 = sum(1 for distance in distances if distance <= 20.0) / len(distances)
    near_30 = sum(1 for distance in distances if distance <= 30.0) / len(distances)
    near_candidate = sum(1 for distance in distances if distance <= candidate_threshold_m) / len(distances)
    near_flags = [distance <= near_threshold_m for distance in distances]
    segments = near_segments(points, near_flags, max_gap_points=max_gap_points, max_gap_seconds=max_gap_seconds)

    row: dict[str, Any] = {
        **base,
        "start_time_utc": iso(min(times).astimezone(timezone.utc)),
        "end_time_utc": iso(max(times).astimezone(timezone.utc)),
        "duration_s_from_points": (max(times) - min(times)).total_seconds(),
        "gpx_length_m": route_length_m,
        "gpx_length_laps": route_length_m / loop_length_m if loop_length_m else None,
        "min_loop_distance_m": min(distances),
        "median_loop_distance_m": median(distances),
        "near_loop_point_fraction_20m": near_20,
        "near_loop_point_fraction_30m": near_30,
        f"near_loop_point_fraction_{int(candidate_threshold_m)}m": near_candidate,
        "mean_hacc_m": median([point["hacc"] for point in points if point["hacc"] is not None]),
        "near_segment_count": len(segments),
    }

    best_segment = max(segments, key=lambda pair: segment_score(points, pair[0], pair[1])) if segments else None
    if best_segment is not None:
        start, end = best_segment
        segment_points = points[start : end + 1]
        segment_stations = stations[start : end + 1]
        segment_distances = distances[start : end + 1]
        unwrapped = [segment_stations[0]]
        deltas: list[float] = []
        for current, previous in zip(segment_stations[1:], segment_stations[:-1], strict=True):
            delta = circular_delta(current, previous, loop_length_m)
            deltas.append(delta)
            unwrapped.append(unwrapped[-1] + delta)
        total_progress_m = unwrapped[-1] - unwrapped[0]
        direction = 1 if total_progress_m >= 0 else -1
        observed_laps = abs(total_progress_m) / loop_length_m
        complete_laps = int(math.floor(observed_laps + completion_tolerance_laps))
        total_abs_delta = sum(abs(delta) for delta in deltas)
        aligned_delta = sum(direction * delta for delta in deltas if delta * direction > 0)
        monotonicity = aligned_delta / total_abs_delta if total_abs_delta > 0 else None
        near_fraction = sum(1 for index in range(start, end + 1) if near_flags[index]) / len(segment_points)
        row.update(
            {
                "best_segment_start_time_utc": iso(segment_points[0]["time"]),
                "best_segment_end_time_utc": iso(segment_points[-1]["time"]),
                "best_segment_start_time_local": zoned_iso(segment_points[0]["time"], workout.get("timezone")),
                "best_segment_end_time_local": zoned_iso(segment_points[-1]["time"], workout.get("timezone")),
                "best_segment_elapsed_s": (segment_points[-1]["time"] - segment_points[0]["time"]).total_seconds(),
                "best_segment_point_count": len(segment_points),
                "best_segment_near_fraction": near_fraction,
                "best_segment_median_loop_distance_m": median(segment_distances),
                "best_segment_max_loop_distance_m": max(segment_distances),
                "observed_laps_on_best_segment": observed_laps,
                "complete_laps_on_best_segment": complete_laps,
                "station_monotonicity": monotonicity,
                "direction": "increasing_station" if direction > 0 else "decreasing_station",
            }
        )

    is_candidate = (
        row["min_loop_distance_m"] <= near_threshold_m
        and (
            row["near_loop_point_fraction_30m"] >= 0.05
            or row.get("best_segment_elapsed_s", 0) >= 120.0
            or row.get("observed_laps_on_best_segment", 0) >= 0.4
        )
    )
    row["is_jackson_candidate"] = bool(is_candidate)
    row["quality_flag"] = (
        "ok"
        if row.get("complete_laps_on_best_segment", 0) > 0
        and (row.get("station_monotonicity") or 0) >= 0.65
        and (row.get("best_segment_near_fraction") or 0) >= 0.60
        else "review"
        if is_candidate
        else None
    )

    feature = None
    if is_candidate:
        feature = {
            "type": "Feature",
            "id": route_file.stem,
            "properties": {key: value for key, value in row.items() if not isinstance(value, (dict, list))},
            "geometry": {
                "type": "LineString",
                "coordinates": [[point["lon"], point["lat"]] for point in points],
            },
        }
    return row, feature


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--export-dir", type=Path, default=DEFAULT_EXPORT_DIR)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--loop-geojson", type=Path, default=DEFAULT_LOOP_GEOJSON)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--near-threshold-m", type=float, default=35.0)
    parser.add_argument("--candidate-threshold-m", type=float, default=60.0)
    parser.add_argument("--max-gap-points", type=int, default=30)
    parser.add_argument("--max-gap-seconds", type=float, default=90.0)
    parser.add_argument("--completion-tolerance-laps", type=float, default=0.12)
    args = parser.parse_args()

    config = load_yaml(args.config)
    measurement_crs = local_crs(config)
    loop_line, loop_length_m, selected_candidate = selected_loop(args.loop_geojson, measurement_crs)
    export_xml = args.export_dir / "export.xml"
    route_dir = args.export_dir / "workout-routes"
    route_to_workout = parse_workouts(export_xml)
    workout_counts = route_to_workout.pop("__workout_counts__", {})

    rows: list[dict[str, Any]] = []
    features: list[dict[str, Any]] = []
    for path in sorted(route_dir.glob("*.gpx")):
        route_path = route_name(path, args.export_dir)
        workout = route_to_workout.get(route_path, {})
        row, feature = analyze_route(
            path,
            route_path,
            workout,
            measurement_crs,
            loop_line,
            loop_length_m,
            near_threshold_m=args.near_threshold_m,
            candidate_threshold_m=args.candidate_threshold_m,
            max_gap_points=args.max_gap_points,
            max_gap_seconds=args.max_gap_seconds,
            completion_tolerance_laps=args.completion_tolerance_laps,
        )
        rows.append(row)
        if feature is not None:
            features.append(feature)

    candidate_rows = [row for row in rows if row.get("is_jackson_candidate")]
    candidate_rows.sort(
        key=lambda row: (
            -(row.get("observed_laps_on_best_segment") or 0.0),
            -(row.get("best_segment_elapsed_s") or 0.0),
            row.get("min_loop_distance_m") or 9999.0,
        )
    )
    top_nearest = sorted(rows, key=lambda row: row.get("min_loop_distance_m") or 9999.0)[:20]
    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "export_dir": str(args.export_dir),
        "export_xml": str(export_xml),
        "route_dir": str(route_dir),
        "route_count": len(rows),
        "matched_workout_route_count": sum(1 for row in rows if row.get("workout_activity_type")),
        "workout_counts_by_type": workout_counts,
        "loop_geojson": str(args.loop_geojson),
        "selected_loop_candidate": selected_candidate,
        "loop_length_m": loop_length_m,
        "near_threshold_m": args.near_threshold_m,
        "candidate_threshold_m": args.candidate_threshold_m,
        "candidate_count": len(candidate_rows),
        "candidate_count_by_activity": {},
        "ok_count": sum(1 for row in candidate_rows if row.get("quality_flag") == "ok"),
        "review_count": sum(1 for row in candidate_rows if row.get("quality_flag") == "review"),
    }
    for row in candidate_rows:
        activity = row.get("workout_activity_type") or "unknown"
        summary["candidate_count_by_activity"][activity] = summary["candidate_count_by_activity"].get(activity, 0) + 1

    output = {
        "summary": summary,
        "routes": candidate_rows,
        "top_nearest_routes": top_nearest,
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_json(args.output_dir / "apple-health-jacksons-garden-candidates.json", output)
    write_csv(args.output_dir / "apple-health-jacksons-garden-candidates.csv", candidate_rows)
    write_json(
        args.output_dir / "apple-health-jacksons-garden-candidates.geojson",
        {"type": "FeatureCollection", "features": features},
    )
    print(json.dumps(summary, indent=2))
    print(f"wrote {args.output_dir / 'apple-health-jacksons-garden-candidates.csv'}")


if __name__ == "__main__":
    main()
