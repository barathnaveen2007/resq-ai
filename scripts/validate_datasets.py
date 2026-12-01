"""Inventory sourced RESQ AI data without modifying original assets."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_ROOT = PROJECT_ROOT / "data"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
VIDEO_SUFFIXES = {".mp4", ".mov", ".avi", ".mkv", ".m4v"}
ANNOTATION_SUFFIXES = {".json", ".csv", ".txt"}
CLASS_COLUMNS = ("class", "class_name", "category", "label")


def _files(directory: Path, suffixes: set[str]) -> list[Path]:
    if not directory.exists():
        return []
    return sorted(
        (path for path in directory.rglob("*") if path.is_file() and path.suffix.lower() in suffixes),
        key=lambda path: path.as_posix().lower(),
    )


def _class_counts_from_rows(rows: list[dict[str, Any]]) -> Counter[str]:
    counts: Counter[str] = Counter()
    for row in rows:
        value = next((row.get(key) for key in CLASS_COLUMNS if row.get(key) not in (None, "")), None)
        if value is not None:
            counts[str(value)] += 1
    return counts


def _inspect_annotation(path: Path) -> tuple[int, Counter[str], str | None]:
    try:
        if path.suffix.lower() == ".csv":
            with path.open(newline="", encoding="utf-8-sig") as source:
                rows = list(csv.DictReader(source))
            return len(rows), _class_counts_from_rows(rows), None

        if path.suffix.lower() == ".txt":
            rows = [line.split() for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
            counts: Counter[str] = Counter()
            for row in rows:
                if row:
                    counts[row[0]] += 1
            return len(rows), counts, None

        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(payload, dict) and isinstance(payload.get("annotations"), list):
            annotations = payload["annotations"]
            categories = {
                category.get("id"): str(category.get("name"))
                for category in payload.get("categories", [])
                if isinstance(category, dict) and "id" in category and category.get("name")
            }
            counts = Counter(
                categories.get(annotation.get("category_id"), str(annotation.get("category_id", "unknown")))
                for annotation in annotations
                if isinstance(annotation, dict)
            )
            return len(annotations), counts, None
        if isinstance(payload, list):
            rows = [row for row in payload if isinstance(row, dict)]
        elif isinstance(payload, dict):
            rows = next(
                (
                    value
                    for key in ("labels", "features", "objects", "points")
                    if isinstance((value := payload.get(key)), list)
                ),
                [],
            )
        else:
            rows = []
        return len(rows), _class_counts_from_rows(rows), None
    except (OSError, UnicodeError, json.JSONDecodeError, csv.Error) as exc:
        return 0, Counter(), f"{path.name}: {type(exc).__name__}: {exc}"


def _read_sources(data_root: Path) -> tuple[list[dict[str, Any]], list[str]]:
    source_path = data_root / "dataset_sources.csv"
    if not source_path.exists():
        return [], [f"Dataset source register missing: {source_path.name}"]
    try:
        with source_path.open(newline="", encoding="utf-8-sig") as source:
            rows = list(csv.DictReader(source))
    except (OSError, UnicodeError, csv.Error) as exc:
        return [], [f"Could not read dataset source register: {type(exc).__name__}: {exc}"]

    sources: list[dict[str, Any]] = []
    missing: list[str] = []
    for row in rows:
        source_record = {key: (value or "").strip() for key, value in row.items() if key}
        sources.append(source_record)
        asset_paths = source_record.get("asset_paths", "")
        present_paths: list[Path] = []
        for raw_path in (part.strip() for part in asset_paths.split(";")):
            if raw_path:
                asset_path = data_root / raw_path
                if asset_path.is_file():
                    present_paths.append(asset_path)
                else:
                    missing.append(f"{source_record.get('dataset_id') or 'unknown'}: {raw_path}")
        source_record["assets_present"] = len(present_paths)
        source_record["asset_bytes"] = sum(path.stat().st_size for path in present_paths)
    return sources, missing


def validate_dataset(data_root: Path = DEFAULT_DATA_ROOT) -> dict[str, Any]:
    """Return a JSON-serializable inventory and provenance/integrity summary."""
    data_root = data_root.resolve()
    image_paths = _files(data_root / "raw" / "images", IMAGE_SUFFIXES)
    video_paths = _files(data_root / "raw" / "videos", VIDEO_SUFFIXES)
    frame_paths = _files(data_root / "video_frames", IMAGE_SUFFIXES)
    processed_image_paths = _files(data_root / "processed" / "images", IMAGE_SUFFIXES)
    annotation_paths = _files(data_root / "annotations" / "original", ANNOTATION_SUFFIXES)
    ground_truth_paths = _files(data_root / "ground_truth", ANNOTATION_SUFFIXES)

    dimensions: Counter[str] = Counter()
    image_details: list[dict[str, Any]] = []
    decode_errors: list[str] = []
    for path in image_paths:
        try:
            with Image.open(path) as image:
                width, height = image.size
                dimensions[f"{width}x{height}"] += 1
                image_details.append(
                    {"path": path.relative_to(data_root).as_posix(), "width": width, "height": height}
                )
        except (OSError, ValueError) as exc:
            decode_errors.append(f"{path.relative_to(data_root).as_posix()}: {type(exc).__name__}: {exc}")

    def inspect_group(paths: list[Path]) -> dict[str, Any]:
        total = 0
        classes: Counter[str] = Counter()
        errors: list[str] = []
        files: list[dict[str, Any]] = []
        for path in paths:
            count, found_classes, error = _inspect_annotation(path)
            total += count
            classes.update(found_classes)
            files.append(
                {
                    "path": path.relative_to(data_root).as_posix(),
                    "records": count,
                    "classes": dict(sorted(found_classes.items())),
                }
            )
            if error:
                errors.append(error)
        return {
            "file_count": len(paths),
            "record_count": total,
            "classes": dict(sorted(classes.items())),
            "files": files,
            "errors": errors,
        }

    sources, missing_source_assets = _read_sources(data_root)
    source_statuses = Counter(source.get("status", "") for source in sources)
    image_count = len(image_paths)
    video_count = len(video_paths)
    ground_truth_count = inspect_group(ground_truth_paths)["record_count"]
    annotation_count = inspect_group(annotation_paths)["record_count"]
    readiness = {
        "real_image_target": {"minimum": 10, "maximum": 20, "current": image_count, "met": 10 <= image_count <= 20},
        "real_video_target": {"minimum": 1, "current": video_count, "met": video_count >= 1},
        "source_annotations_target": {"minimum": 1, "current": annotation_count, "met": annotation_count >= 1},
        "verified_ground_truth_target": {"minimum": 1, "current": ground_truth_count, "met": ground_truth_count >= 1},
        "missing_registered_assets": len(missing_source_assets),
        "source_statuses": dict(sorted(source_statuses.items())),
    }
    return {
        "data_root": str(data_root),
        "readiness": readiness,
        "images": {
            "count": len(image_paths),
            "decoded_count": len(image_details),
            "bytes": sum(path.stat().st_size for path in image_paths),
            "dimensions": dict(sorted(dimensions.items())),
            "files": image_details,
            "decode_errors": decode_errors,
        },
        "videos": {
            "count": len(video_paths),
            "bytes": sum(path.stat().st_size for path in video_paths),
            "files": [path.relative_to(data_root).as_posix() for path in video_paths],
        },
        "video_frames": {
            "count": len(frame_paths),
            "files": [path.relative_to(data_root).as_posix() for path in frame_paths],
        },
        "processed_images": {
            "count": len(processed_image_paths),
            "files": [path.relative_to(data_root).as_posix() for path in processed_image_paths],
        },
        "annotations": inspect_group(annotation_paths),
        "ground_truth": inspect_group(ground_truth_paths),
        "missing_files": sorted(missing_source_assets),
        "sources": sources,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-root",
        type=Path,
        default=DEFAULT_DATA_ROOT,
        help="Dataset root containing dataset_sources.csv (default: ./data)",
    )
    args = parser.parse_args()
    print(json.dumps(validate_dataset(args.data_root), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
