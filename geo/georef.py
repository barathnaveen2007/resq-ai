"""Photogrammetric ray-plane georeferencing (pixel -> camera ray -> ENU -> WGS84)."""

from __future__ import annotations

import math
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
    by_key: dict[tuple[str, int], FrameMetadata] = {
        (m.source_file, m.frame_index): m for m in metadata_list
    }
    by_file: dict[str, FrameMetadata] = {}
    for m in metadata_list:
        by_file.setdefault(m.source_file, m)

    out: list[DetectionRecord] = []
    for det in detections:
        meta = by_key.get((det.source_file, det.frame_index)) or by_file.get(det.source_file)
        if meta is None:
            out.append(
                det.model_copy(
                    update={
                        "lat": None,
                        "lon": None,
                        "alt": None,
                        "coord_status": CoordStatus.UNAVAILABLE,
                        "coord_reason": f"No metadata found for {det.source_file} frame {det.frame_index}",
                        "est_error_m": None,
                    }
                )
            )
            continue

        pose, missing = meta.to_pose_if_complete()
        if pose is None or meta.intrinsics is None:
            out.append(
                det.model_copy(
                    update={
                        "lat": None,
                        "lon": None,
                        "alt": None,
                        "coord_status": CoordStatus.UNAVAILABLE,
                        "coord_reason": f"Missing metadata fields: {', '.join(missing)}",
                        "est_error_m": None,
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
                    }
                )
            )
            continue

        lat, lon = enu_to_wgs84(enu[0], enu[1], pose.lat, pose.lon)
        hdop = meta.gnss_hdop_m if meta.gnss_hdop_m is not None else 1.5
        att_deg = meta.attitude_uncertainty_deg if meta.attitude_uncertainty_deg is not None else 1.0
        est_err = round(hdop + pose.alt_m * math.tan(math.radians(att_deg)), 2)

        out.append(
            det.model_copy(
                update={
                    "lat": round(lat, 7),
                    "lon": round(lon, 7),
                    "alt": round(pose.ground_elevation_m, 2),
                    "coord_status": CoordStatus.ESTIMATED,
                    "coord_reason": "Estimated via ray-plane intersection from UAV GNSS, attitude, and intrinsics",
                    "est_error_m": est_err,
                }
            )
        )
    return out
