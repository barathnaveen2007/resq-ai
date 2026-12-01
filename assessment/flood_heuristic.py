"""Deterministic RGB/HSV flood & standing water heuristic (explicitly labelled ESTIMATED)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np

import config
from agents.schemas import CameraIntrinsics, DataOrigin, FloodAssessment, UAVPose
from geo.georef import enu_to_wgs84, pixel_to_ground_enu


def estimate_flood_extent(
    image_path: str | Path,
    uav_pose: Optional[UAVPose] = None,
    intrinsics: Optional[CameraIntrinsics] = None,
    output_dir: str | Path | None = None,
    data_origin: DataOrigin = DataOrigin.ESTIMATED,
) -> tuple[FloodAssessment, Optional[np.ndarray]]:
    """Estimate floodwater coverage using HSV turbid/clear water heuristic."""
    p = Path(image_path)
    img = cv2.imread(str(p))
    if img is None or img.size == 0:
        return (
            FloodAssessment(
                flooded_area_pct=0.0,
                data_origin=data_origin,
            ),
            None,
        )

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    # Turbid muddy floodwater (warm brown-tan, moderate sat) + clear/dark water (cyan-blue)
    turbid_mask = cv2.inRange(hsv, np.array([10, 35, 60]), np.array([35, 165, 185]))
    blue_mask = cv2.inRange(hsv, np.array([85, 40, 40]), np.array([130, 255, 220]))
    mask = cv2.bitwise_or(turbid_mask, blue_mask)

    kernel = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    flooded_pct = round(float(np.count_nonzero(mask)) / float(mask.size) * 100.0, 2)

    out_dir = Path(output_dir) if output_dir else config.ANNOTATED_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    overlay_path = out_dir / f"flood_overlay_{p.stem}.png"
    overlay = img.copy()
    overlay[mask > 0] = (255, 165, 61)  # Info blue-cyan tint in BGR
    blended = cv2.addWeighted(overlay, 0.45, img, 0.55, 0)
    cv2.imwrite(str(overlay_path), blended)

    flooded_m2: Optional[float] = None
    geojson_fc: Optional[dict[str, Any]] = None
    if uav_pose is not None and intrinsics is not None:
        gsd = uav_pose.alt_m / max(1.0, intrinsics.fx)
        flooded_m2 = round(float(np.count_nonzero(mask)) * (gsd ** 2), 1)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        features = []
        for idx, cnt in enumerate(sorted(contours, key=cv2.contourArea, reverse=True)[:5]):
            if cv2.contourArea(cnt) < 500:
                continue
            eps = 0.02 * cv2.arcLength(cnt, True)
            approx = cv2.approxPolyDP(cnt, eps, True)
            ring = []
            for pt in approx[:, 0, :]:
                enu = pixel_to_ground_enu(float(pt[0]), float(pt[1]), uav_pose, intrinsics)
                if enu is not None:
                    lat, lon = enu_to_wgs84(enu[0], enu[1], uav_pose.lat, uav_pose.lon)
                    ring.append([round(lon, 7), round(lat, 7)])
            if len(ring) >= 3:
                ring.append(ring[0])
                features.append(
                    {
                        "type": "Feature",
                        "properties": {"id": f"flood-zone-{idx + 1}", "data_origin": data_origin.value},
                        "geometry": {"type": "Polygon", "coordinates": [ring]},
                    }
                )
        if features:
            geojson_fc = {"type": "FeatureCollection", "features": features}

    return (
        FloodAssessment(
            flooded_area_pct=flooded_pct,
            flooded_area_m2=flooded_m2,
            flood_polygons_geojson=geojson_fc,
            flood_overlay_path=str(overlay_path),
            data_origin=data_origin,
        ),
        mask,
    )
