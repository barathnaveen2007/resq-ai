"""Photogrammetric ray-plane georeferencing (pixel -> camera ray -> ENU -> WGS84)."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Optional

import numpy as np
from pyproj import Proj

from agents.schemas import (
    CameraIntrinsics,
    CoordStatus,
    DetectionRecord,
    FrameMetadata,
    UAVPose,
)

_MAX_TELEMETRY_TIME_DELTA_SECONDS = 2.0


def _parse_aware_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def _is_nmea_metadata(meta: FrameMetadata) -> bool:
    return "nmea" in meta.metadata_source.lower().split("+")


def _match_metadata(
    det: DetectionRecord,
    metadata_by_file: dict[str, list[FrameMetadata]],
) -> FrameMetadata | None:
    records = metadata_by_file.get(det.source_file, [])
    if not records:
        return None
    if len(records) == 1 and not _is_nmea_metadata(records[0]):
        return records[0]

    det_time = _parse_aware_timestamp(det.timestamp)
    timed_records: list[tuple[float, FrameMetadata]] = []
    if det_time is not None:
        timed_records = [
            (abs((meta_time - det_time).total_seconds()), meta)
            for meta in records
            if not (
                _is_nmea_metadata(meta)
                and det.timestamp_source != "capture_time"
            )
            if (meta_time := _parse_aware_timestamp(meta.timestamp)) is not None
        ]
    time_matches = [
        (delta, meta)
        for delta, meta in timed_records
        if delta <= _MAX_TELEMETRY_TIME_DELTA_SECONDS
    ]
    if time_matches:
        time_matches.sort(key=lambda pair: pair[0])
        anchor = next(
            (meta for _, meta in time_matches if _is_nmea_metadata(meta)),
            time_matches[0][1],
        )
        exact_records = [
            meta
            for meta in records
            if not _is_nmea_metadata(meta) and meta.frame_index == det.frame_index
        ]
        supplements = [
            meta for _, meta in time_matches if meta is not anchor
        ]
        supplements.extend(
            meta
            for meta in exact_records
            if meta is not anchor and meta not in supplements
        )
        updates: dict[str, object] = {}
        camera_fields = (
            "alt_m",
            "ground_elevation_m",
            "yaw_deg",
            "pitch_deg",
            "roll_deg",
            "intrinsics",
            "attitude_uncertainty_deg",
        )
        for field in camera_fields:
            if getattr(anchor, field) is None:
                value = next(
                    (getattr(meta, field) for meta in supplements if getattr(meta, field) is not None),
                    None,
                )
                if value is not None:
                    updates[field] = value
        if supplements:
            updates["metadata_source"] = "+".join(
                sorted({anchor.metadata_source, *(meta.metadata_source for meta in supplements)})
            )
            sources = sorted(
                {
                    anchor.positioning_source,
                    *(meta.positioning_source for meta in supplements if meta.positioning_source != "unknown"),
                }
            )
            updates["positioning_source"] = " + ".join(sources)
        return anchor.model_copy(update=updates) if updates else anchor

    exact = next(
        (
            meta
            for meta in records
            if not _is_nmea_metadata(meta)
            and meta.frame_index == det.frame_index
        ),
        None,
    )
    if exact is not None:
        return exact

    return None


def pixel_to_ground_enu(
    u: float, v: float, pose: UAVPose, intrinsics: CameraIntrinsics
) -> Optional[tuple[float, float]]:
    """Project image pixel (u, v) to local ENU (east_m, north_m) on ground plane z = -pose.alt_m.

    Returns None if the ray does not intersect the ground plane (points at/above horizon).
    """
    x_cam = (u - intrinsics.cx) / intrinsics.fx
    y_cam = (v - intrinsics.cy) / intrinsics.fy
    z_cam = 1.0

    # Roll around optical axis (+z_cam)
    r = math.radians(pose.roll_deg)
    xr = x_cam * math.cos(r) - y_cam * math.sin(r)
    yr = x_cam * math.sin(r) + y_cam * math.cos(r)
    zr = z_cam

    # Pitch from horizontal (-90 = nadir straight down, 0 = horizon looking North)
    p = math.radians(pose.pitch_deg)
    e0 = xr
    n0 = yr * math.sin(p) + zr * math.cos(p)
    u0 = -yr * math.cos(p) + zr * math.sin(p)

    # Yaw clockwise from True North (0=N, 90=E)
    y = math.radians(pose.yaw_deg)
    east = e0 * math.cos(y) + n0 * math.sin(y)
    north = -e0 * math.sin(y) + n0 * math.cos(y)
    up = u0

    if up >= -1e-6:
        return None

    t = -pose.alt_m / up
    return (t * east, t * north)


def enu_to_wgs84(east_m: float, north_m: float, origin_lat: float, origin_lon: float) -> tuple[float, float]:
    """Convert local ENU offset in meters to WGS84 (lat, lon) via Azimuthal Equidistant."""
    proj = Proj(proj="aeqd", lat_0=origin_lat, lon_0=origin_lon, datum="WGS84", units="m")
    lon, lat = proj(east_m, north_m, inverse=True)
    return float(lat), float(lon)


def georeference_detections(
    detections: list[DetectionRecord], metadata_list: list[FrameMetadata]
) -> list[DetectionRecord]:
    """Georeference detections using matched FrameMetadata; never invents coordinates."""
    by_file: dict[str, list[FrameMetadata]] = {}
    for m in metadata_list:
        by_file.setdefault(m.source_file, []).append(m)

    out: list[DetectionRecord] = []
    for det in detections:
        meta = _match_metadata(det, by_file)
        if meta is None:
            reason = (
                f"No UTC telemetry epoch within {_MAX_TELEMETRY_TIME_DELTA_SECONDS:.1f}s"
                if by_file.get(det.source_file)
                else f"No metadata found for {det.source_file} frame {det.frame_index}"
            )
            out.append(
                det.model_copy(
                    update={
                        "lat": None,
                        "lon": None,
                        "alt": None,
                        "coord_status": CoordStatus.UNAVAILABLE,
                        "coord_reason": reason,
                        "est_error_m": None,
                        "positioning_source": "unknown",
                        "gnss_fix_valid": None,
                        "gnss_fix_quality": None,
                        "gnss_fix_type": None,
                        "gnss_altitude_m": None,
                        "altitude_reference": "unknown",
                        "gnss_constellations": [],
                        "gnss_satellites_used": None,
                        "gnss_satellites_in_view": None,
                        "gnss_hdop": None,
                        "gnss_horizontal_sigma_m": None,
                        "gnss_horizontal_accuracy_m": None,
                        "nmea_checksums": [],
                        "nmea_checksum_status": "not_applicable",
                    }
                )
            )
            continue

        pose, missing = meta.to_pose_if_complete()
        if pose is None or meta.intrinsics is None:
            reason = (
                "Receiver reported an invalid GNSS fix"
                if meta.gnss_fix_valid is False
                else f"Missing metadata fields: {', '.join(missing)}"
            )
            out.append(
                det.model_copy(
                    update={
                        "lat": None,
                        "lon": None,
                        "alt": None,
                        "coord_status": CoordStatus.UNAVAILABLE,
                        "coord_reason": reason,
                        "est_error_m": None,
                        "positioning_source": meta.positioning_source,
                        "gnss_fix_valid": meta.gnss_fix_valid,
                        "gnss_fix_quality": meta.gnss_fix_quality,
                        "gnss_fix_type": meta.gnss_fix_type,
                        "gnss_altitude_m": meta.gnss_altitude_m,
                        "altitude_reference": meta.altitude_reference,
                        "gnss_constellations": meta.gnss_constellations,
                        "gnss_satellites_used": meta.gnss_satellites_used,
                        "gnss_satellites_in_view": meta.gnss_satellites_in_view,
                        "gnss_hdop": meta.gnss_hdop,
                        "gnss_horizontal_sigma_m": meta.gnss_horizontal_sigma_m,
                        "gnss_horizontal_accuracy_m": meta.gnss_horizontal_accuracy_m,
                        "nmea_checksums": meta.nmea_checksums,
                        "nmea_checksum_status": meta.nmea_checksum_status,
                    }
                )
            )
            continue

        x1, y1, x2, y2 = det.bbox_xyxy
        u_c = 0.5 * (x1 + x2)
        v_c = 0.5 * (y1 + y2)
        enu = pixel_to_ground_enu(u_c, v_c, pose, meta.intrinsics)
        if enu is None:
            out.append(
                det.model_copy(
                    update={
                        "lat": None,
                        "lon": None,
                        "alt": None,
                        "coord_status": CoordStatus.UNAVAILABLE,
                        "coord_reason": "Camera ray points at or above horizon (no ground intersection)",
                        "est_error_m": None,
                        "positioning_source": meta.positioning_source,
                        "gnss_fix_valid": meta.gnss_fix_valid,
                        "gnss_fix_quality": meta.gnss_fix_quality,
                        "gnss_fix_type": meta.gnss_fix_type,
                        "gnss_altitude_m": meta.gnss_altitude_m,
                        "altitude_reference": meta.altitude_reference,
                        "gnss_constellations": meta.gnss_constellations,
                        "gnss_satellites_used": meta.gnss_satellites_used,
                        "gnss_satellites_in_view": meta.gnss_satellites_in_view,
                        "gnss_hdop": meta.gnss_hdop,
                        "gnss_horizontal_sigma_m": meta.gnss_horizontal_sigma_m,
                        "gnss_horizontal_accuracy_m": meta.gnss_horizontal_accuracy_m,
                        "nmea_checksums": meta.nmea_checksums,
                        "nmea_checksum_status": meta.nmea_checksum_status,
                    }
                )
            )
            continue

        lat, lon = enu_to_wgs84(enu[0], enu[1], pose.lat, pose.lon)
        est_err = (
            round(meta.gnss_horizontal_accuracy_m, 2)
            if meta.gnss_horizontal_accuracy_m is not None
            else None
        )

        out.append(
            det.model_copy(
                update={
                    "lat": round(lat, 7),
                    "lon": round(lon, 7),
                    "alt": round(pose.ground_elevation_m, 2),
                    "coord_status": CoordStatus.ESTIMATED,
                    "coord_reason": "Estimated via ray-plane intersection from timestamp-matched GNSS, attitude, and intrinsics",
                    "est_error_m": est_err,
                    "positioning_source": meta.positioning_source,
                    "gnss_fix_valid": meta.gnss_fix_valid,
                    "gnss_fix_quality": meta.gnss_fix_quality,
                    "gnss_fix_type": meta.gnss_fix_type,
                    "gnss_altitude_m": meta.gnss_altitude_m,
                    "altitude_reference": meta.altitude_reference,
                    "gnss_constellations": meta.gnss_constellations,
                    "gnss_satellites_used": meta.gnss_satellites_used,
                    "gnss_satellites_in_view": meta.gnss_satellites_in_view,
                    "gnss_hdop": meta.gnss_hdop,
                    "gnss_horizontal_sigma_m": meta.gnss_horizontal_sigma_m,
                    "gnss_horizontal_accuracy_m": meta.gnss_horizontal_accuracy_m,
                    "nmea_checksums": meta.nmea_checksums,
                    "nmea_checksum_status": meta.nmea_checksum_status,
                }
            )
        )
    return out
