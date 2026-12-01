"""Metadata extraction from EXIF, DJI-style SRT, JSON, and CSV (never fabricates)."""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any

from PIL import Image, ExifTags

from agents.schemas import CameraIntrinsics, FrameMetadata


def _dms_to_deg(dms: Any, ref: str) -> float | None:
    try:
        d = float(dms[0])
        m = float(dms[1])
        s = float(dms[2])
        val = d + m / 60.0 + s / 3600.0
        if ref in ("S", "W"):
            val = -val
        return val
    except Exception:
        return None


def _parse_gnss_constellations(value: Any) -> list[str]:
    if isinstance(value, str):
        values = re.split(r"[,;]", value)
    elif isinstance(value, list):
        values = value
    else:
        return []
    return [item.strip() for item in values if isinstance(item, str) and item.strip()]


def _parse_optional_bool(value: Any) -> bool | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().lower()
    if normalized in {"true", "1", "yes", "valid"}:
        return True
    if normalized in {"false", "0", "no", "invalid"}:
        return False
    return None


def parse_exif_metadata(image_path: str | Path) -> FrameMetadata:
    """Extract GNSS and focal length from image EXIF if present; missing fields stay None."""
    p = Path(image_path)
    meta = FrameMetadata(source_file=p.name, metadata_source="exif")
    try:
        with Image.open(p) as img:
            w, h = img.size
            exif_raw = img.getexif()
            if not exif_raw:
                meta.missing_fields = ["lat", "lon", "alt_m", "yaw_deg", "pitch_deg", "roll_deg", "intrinsics"]
                return meta
            exif = {ExifTags.TAGS.get(k, k): v for k, v in exif_raw.items()}
            gps_info = exif.get("GPSInfo")
            if isinstance(gps_info, dict):
                gps = {ExifTags.GPSTAGS.get(k, k): v for k, v in gps_info.items()}
                if "GPSLatitude" in gps and "GPSLatitudeRef" in gps:
                    meta.lat = _dms_to_deg(gps["GPSLatitude"], str(gps["GPSLatitudeRef"]))
                if "GPSLongitude" in gps and "GPSLongitudeRef" in gps:
                    meta.lon = _dms_to_deg(gps["GPSLongitude"], str(gps["GPSLongitudeRef"]))
                if "GPSAltitude" in gps:
                    meta.gnss_altitude_m = float(gps["GPSAltitude"])
                    meta.altitude_reference = "MSL"
                if "GPSLatitude" in gps and "GPSLongitude" in gps:
                    meta.positioning_source = "EXIF GPS"
            if "DateTimeOriginal" in exif:
                meta.timestamp = str(exif["DateTimeOriginal"])
            focal_35 = exif.get("FocalLengthIn35mmFilm")
            if focal_35:
                fx = float(focal_35) * (w / 36.0)
                meta.intrinsics = CameraIntrinsics(
                    fx=fx, fy=fx, cx=w / 2.0, cy=h / 2.0,
                    image_width=w, image_height=h, source="exif_focal_35mm",
                )
    except Exception as exc:
        meta.warnings.append(f"EXIF read warning: {exc}")

    _, missing = meta.to_pose_if_complete()
    meta.missing_fields = missing
    return meta


def parse_dji_srt(srt_text: str, source_file: str = "uav_video.mp4") -> list[FrameMetadata]:
    """Parse DJI-style SRT telemetry blocks into FrameMetadata records."""
    blocks = re.split(r"\r?\n\r?\n", srt_text.strip())
    records: list[FrameMetadata] = []
    for idx, block in enumerate(blocks):
        if not block.strip():
            continue
        lat_m = re.search(r"latitude\s*:\s*([+-]?\d+(?:\.\d+)?)", block, re.IGNORECASE)
        lon_m = re.search(r"longitude\s*:\s*([+-]?\d+(?:\.\d+)?)", block, re.IGNORECASE)
        alt_m = re.search(r"rel_alt\s*:\s*([+-]?\d+(?:\.\d+)?)", block, re.IGNORECASE)
        abs_alt_m = re.search(r"abs_alt\s*:\s*([+-]?\d+(?:\.\d+)?)", block, re.IGNORECASE)
        yaw_m = re.search(r"gb_yaw\s*:\s*([+-]?\d+(?:\.\d+)?)", block, re.IGNORECASE)
        pitch_m = re.search(r"gb_pitch\s*:\s*([+-]?\d+(?:\.\d+)?)", block, re.IGNORECASE)
        roll_m = re.search(r"gb_roll\s*:\s*([+-]?\d+(?:\.\d+)?)", block, re.IGNORECASE)
        ts_m = re.search(r"(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}(?:\.\d+)?)", block)

        meta = FrameMetadata(
            source_file=source_file,
            frame_index=idx,
            timestamp=ts_m.group(1) if ts_m else None,
            lat=float(lat_m.group(1)) if lat_m else None,
            lon=float(lon_m.group(1)) if lon_m else None,
            alt_m=float(alt_m.group(1)) if alt_m else None,
            gnss_altitude_m=float(abs_alt_m.group(1)) if abs_alt_m else None,
            altitude_reference="MSL" if abs_alt_m else "AGL",
            yaw_deg=float(yaw_m.group(1)) if yaw_m else None,
            pitch_deg=float(pitch_m.group(1)) if pitch_m else None,
            roll_deg=float(roll_m.group(1)) if roll_m else None,
            positioning_source="DJI SRT GNSS" if lat_m and lon_m else "unknown",
            metadata_source="srt",
        )
        _, missing = meta.to_pose_if_complete()
        meta.missing_fields = missing
        records.append(meta)
    return records


def parse_metadata_json(raw: bytes | str) -> list[FrameMetadata]:
    """Parse JSON metadata (single object or {'frames': [...]}) into FrameMetadata."""
    text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    data = json.loads(text)
    items = data.get("frames", [data]) if isinstance(data, dict) else data
    out: list[FrameMetadata] = []
    for item in items:
        intr = item.get("intrinsics")
        intr_obj = CameraIntrinsics(**intr) if isinstance(intr, dict) else None
        meta = FrameMetadata(
            source_file=str(item.get("source_file", "unknown")),
            frame_index=int(item.get("frame_index", 0)),
            timestamp=item.get("timestamp"),
            lat=item.get("lat"),
            lon=item.get("lon"),
            alt_m=item.get("alt_m"),
            gnss_altitude_m=item.get("gnss_altitude_m"),
            altitude_reference=item.get("altitude_reference", "AGL"),
            ground_elevation_m=item.get("ground_elevation_m"),
            yaw_deg=item.get("yaw_deg"),
            pitch_deg=item.get("pitch_deg"),
            roll_deg=item.get("roll_deg"),
            intrinsics=intr_obj,
            gnss_hdop_m=item.get("gnss_hdop_m"),
            gnss_hdop=item.get("gnss_hdop"),
            gnss_pdop=item.get("gnss_pdop"),
            gnss_vdop=item.get("gnss_vdop"),
            gnss_constellations=_parse_gnss_constellations(item.get("gnss_constellations")),
            gnss_fix_valid=_parse_optional_bool(item.get("gnss_fix_valid")),
            gnss_fix_quality=item.get("gnss_fix_quality"),
            gnss_fix_type=item.get("gnss_fix_type"),
            gnss_satellites_used=item.get("gnss_satellites_used"),
            gnss_satellites_in_view=item.get("gnss_satellites_in_view"),
            gnss_latitude_sigma_m=item.get("gnss_latitude_sigma_m"),
            gnss_longitude_sigma_m=item.get("gnss_longitude_sigma_m"),
            gnss_altitude_sigma_m=item.get("gnss_altitude_sigma_m"),
            gnss_horizontal_sigma_m=item.get("gnss_horizontal_sigma_m"),
            gnss_horizontal_accuracy_m=item.get("gnss_horizontal_accuracy_m"),
            attitude_uncertainty_deg=item.get("attitude_uncertainty_deg"),
            positioning_source=item.get(
                "positioning_source",
                "JSON GNSS telemetry" if item.get("lat") is not None and item.get("lon") is not None else "unknown",
            ),
            receiver_model=item.get("receiver_model"),
            metadata_source="json",
        )
        _, missing = meta.to_pose_if_complete()
        meta.missing_fields = missing
        out.append(meta)
    return out


def parse_metadata_csv(raw: bytes | str) -> list[FrameMetadata]:
    """Parse CSV metadata rows into FrameMetadata."""
    text = raw.decode("utf-8") if isinstance(raw, bytes) else raw
    rows = list(csv.DictReader(io.StringIO(text)))
    out: list[FrameMetadata] = []
    for r in rows:
        def _flt(k: str) -> float | None:
            v = r.get(k)
            return float(v) if v not in (None, "") else None

        def _int(k: str) -> int | None:
            value = _flt(k)
            return int(value) if value is not None else None

        intr = None
        if all(_flt(k) is not None for k in ("fx", "fy", "cx", "cy", "image_width", "image_height")):
            intr = CameraIntrinsics(
                fx=float(r["fx"]),
                fy=float(r["fy"]),
                cx=float(r["cx"]),
                cy=float(r["cy"]),
                image_width=int(float(r["image_width"])),
                image_height=int(float(r["image_height"])),
                source="csv",
            )
        meta = FrameMetadata(
            source_file=str(r.get("source_file") or "unknown"),
            frame_index=int(float(r.get("frame_index") or 0)),
            timestamp=r.get("timestamp") or None,
            lat=_flt("lat"),
            lon=_flt("lon"),
            alt_m=_flt("alt_m"),
            yaw_deg=_flt("yaw_deg"),
            pitch_deg=_flt("pitch_deg"),
            roll_deg=_flt("roll_deg"),
            intrinsics=intr,
            gnss_altitude_m=_flt("gnss_altitude_m"),
            altitude_reference=r.get("altitude_reference") or "AGL",
            ground_elevation_m=_flt("ground_elevation_m"),
            gnss_hdop_m=_flt("gnss_hdop_m"),
            gnss_hdop=_flt("gnss_hdop"),
            gnss_pdop=_flt("gnss_pdop"),
            gnss_vdop=_flt("gnss_vdop"),
            gnss_constellations=_parse_gnss_constellations(r.get("gnss_constellations")),
            gnss_fix_valid=_parse_optional_bool(r.get("gnss_fix_valid")),
            gnss_fix_quality=_int("gnss_fix_quality"),
            gnss_fix_type=r.get("gnss_fix_type") or None,
            gnss_satellites_used=_int("gnss_satellites_used"),
            gnss_satellites_in_view=_int("gnss_satellites_in_view"),
            gnss_latitude_sigma_m=_flt("gnss_latitude_sigma_m"),
            gnss_longitude_sigma_m=_flt("gnss_longitude_sigma_m"),
            gnss_altitude_sigma_m=_flt("gnss_altitude_sigma_m"),
            gnss_horizontal_sigma_m=_flt("gnss_horizontal_sigma_m"),
            gnss_horizontal_accuracy_m=_flt("gnss_horizontal_accuracy_m"),
            attitude_uncertainty_deg=_flt("attitude_uncertainty_deg"),
            positioning_source=r.get("positioning_source")
            or ("CSV GNSS telemetry" if r.get("lat") and r.get("lon") else "unknown"),
            receiver_model=r.get("receiver_model") or None,
            metadata_source="csv",
        )
        _, missing = meta.to_pose_if_complete()
        meta.missing_fields = missing
        out.append(meta)
    return out
