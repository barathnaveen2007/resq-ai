"""Safe file & upload validators with plain-language error messages."""

from __future__ import annotations

import csv
import io
import json
import math
from pathlib import Path
from typing import Any

import cv2
import numpy as np

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
VIDEO_EXTS = {".mp4", ".mov", ".avi"}
GEOJSON_EXTS = {".geojson", ".json"}
META_EXTS = {".json", ".csv", ".srt"}
GT_EXTS = {".csv", ".json"}
_WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def safe_upload_filename(filename: str) -> str:
    """Return a path-free filename safe to use inside an upload directory."""
    basename = filename.replace("\\", "/").rsplit("/", 1)[-1]
    safe_name = "".join(char for char in basename if char.isalnum() or char in "._-").rstrip(".")
    if safe_name in {"", ".", ".."}:
        return "upload"
    if safe_name.split(".", 1)[0].upper() in _WINDOWS_RESERVED_NAMES:
        return f"upload_{safe_name}"
    return safe_name


def validate_image_file(path_or_bytes: str | Path | bytes, filename: str = "") -> tuple[bool, str, np.ndarray | None]:
    """Validate an image file or raw bytes and decode with OpenCV."""
    name = filename or (Path(path_or_bytes).name if isinstance(path_or_bytes, (str, Path)) else "upload")
    ext = Path(name).suffix.lower()
    if ext and ext not in IMAGE_EXTS:
        return False, f"Unsupported image format '{ext}'. Supported: {', '.join(sorted(IMAGE_EXTS))}.", None
    try:
        if isinstance(path_or_bytes, (str, Path)):
            p = Path(path_or_bytes)
            if not p.exists() or p.stat().st_size == 0:
                return False, f"Image file '{p.name}' is missing or empty.", None
            img = cv2.imread(str(p))
        else:
            if not path_or_bytes:
                return False, f"Uploaded image '{name}' is empty.", None
            arr = np.frombuffer(path_or_bytes, dtype=np.uint8)
            img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None or img.size == 0:
            return False, f"Could not decode image '{name}'. The file may be corrupted.", None
        return True, "Valid image", img
    except Exception as exc:
        return False, f"Image validation error for '{name}': {exc}", None


def validate_video_file(path: str | Path) -> tuple[bool, str, dict[str, Any] | None]:
    """Validate a video file can be opened and has at least 1 frame."""
    p = Path(path)
    if p.suffix.lower() not in VIDEO_EXTS:
        return False, f"Unsupported video format '{p.suffix}'. Supported: {', '.join(sorted(VIDEO_EXTS))}.", None
    if not p.exists() or p.stat().st_size == 0:
        return False, f"Video file '{p.name}' is missing or empty.", None
    cap = cv2.VideoCapture(str(p))
    if not cap.isOpened():
        return False, f"Could not open video '{p.name}'. Codec or file may be invalid.", None
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    cap.release()
    if frame_count <= 0:
        return False, f"Video '{p.name}' contains 0 readable frames.", None
    if not math.isfinite(fps) or fps <= 0:
        return False, f"Video '{p.name}' has invalid frame-rate metadata.", None
    return True, "Valid video", {
        "frame_count": frame_count,
        "fps": fps,
        "duration_s": frame_count / fps,
    }


def validate_geojson_bytes(raw: bytes | str, filename: str = "layers.geojson") -> tuple[bool, str, dict[str, Any] | None]:
    """Validate GeoJSON FeatureCollection structure."""
    ext = Path(filename).suffix.lower()
    if ext and ext not in GEOJSON_EXTS:
        return False, f"Unsupported GeoJSON extension '{ext}'.", None
    try:
        text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
        data = json.loads(text)
        if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
            return False, "GeoJSON must be a FeatureCollection object.", None
        if not isinstance(data.get("features"), list):
            return False, "GeoJSON FeatureCollection must contain a 'features' list.", None
        return True, f"Valid GeoJSON ({len(data['features'])} features)", data
    except Exception as exc:
        return False, f"Invalid GeoJSON in '{filename}': {exc}", None


def validate_ground_truth_bytes(raw: bytes | str, filename: str = "ground_truth.csv") -> tuple[bool, str, list[dict[str, Any]] | None]:
    """Validate ground truth CSV or JSON checkpoints."""
    ext = Path(filename).suffix.lower()
    if ext not in GT_EXTS:
        return False, f"Unsupported ground truth format '{ext}'. Use .csv or .json.", None
    try:
        text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
        rows: list[dict[str, Any]]
        if ext == ".json":
            parsed = json.loads(text)
            rows = parsed if isinstance(parsed, list) else parsed.get("points", [])
        else:
            rows = list(csv.DictReader(io.StringIO(text)))
        if not rows:
            return False, "Ground truth file contains no rows.", None
        valid_rows: list[dict[str, Any]] = []
        for idx, r in enumerate(rows):
            lat = float(r["lat"])
            lon = float(r["lon"])
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                return False, f"Row {idx + 1} has out-of-range lat/lon ({lat}, {lon}).", None
            valid_rows.append(
                {
                    "id": str(r.get("id") or f"gt-{idx + 1}"),
                    "target_detection_id": r.get("target_detection_id") or None,
                    "class_name": r.get("class") or r.get("class_name") or None,
                    "lat": lat,
                    "lon": lon,
                    "label": r.get("label") or None,
                }
            )
        return True, f"Valid ground truth ({len(valid_rows)} points)", valid_rows
    except KeyError as exc:
        return False, f"Ground truth missing required column: {exc}", None
    except Exception as exc:
        return False, f"Invalid ground truth file '{filename}': {exc}", None
