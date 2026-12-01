"""Georeferencing accuracy evaluation against ground-truth checkpoints."""

from __future__ import annotations

import math
import statistics
from pyproj import Geod

from agents.schemas import (
    CoordStatus,
    DataOrigin,
    DetectionRecord,
    GeorefEvaluationResult,
    GroundTruthPoint,
)

_GEOD = Geod(ellps="WGS84")


def geodesic_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute WGS84 geodesic distance in meters."""
    _, _, dist = _GEOD.inv(lon1, lat1, lon2, lat2)
    return float(dist)


def evaluate_georeferencing(
    detections: list[DetectionRecord],
    ground_truth: list[GroundTruthPoint],
    target_error_m: float = 10.0,
    data_origin: DataOrigin = DataOrigin.REAL,
) -> tuple[GeorefEvaluationResult, list[DetectionRecord]]:
    """Evaluate georeferenced detections against ground truth; never fabricates errors."""
    if not ground_truth:
        return (
            GeorefEvaluationResult(
                evaluated=False,
                target_error_m=target_error_m,
                status_label="Not evaluated",
                note="No ground truth checkpoints provided.",
                data_origin=data_origin,
            ),
            detections,
        )

    geo_dets = [
        d for d in detections
        if d.coord_status != CoordStatus.UNAVAILABLE and d.lat is not None and d.lon is not None
    ]
    if not geo_dets:
        return (
            GeorefEvaluationResult(
                evaluated=False,
                target_error_m=target_error_m,
                status_label="Not evaluated",
                note="No georeferenced detections available to compare against ground truth.",
                data_origin=data_origin,
            ),
            detections,
        )

    det_by_id = {d.id: d for d in geo_dets}
    errors: list[float] = []
    per_point: list[dict] = []
    verified_errors: dict[str, float] = {}

    for gt in ground_truth:
        matched = det_by_id.get(gt.target_detection_id) if gt.target_detection_id else None
        if matched is None:
            candidates = [
                d for d in geo_dets
                if not gt.class_name or d.class_name == gt.class_name
            ] or geo_dets
            matched = min(
                candidates,
                key=lambda d: geodesic_distance_m(gt.lat, gt.lon, d.lat, d.lon),  # type: ignore[arg-type]
            )
        err_m = geodesic_distance_m(gt.lat, gt.lon, matched.lat, matched.lon)  # type: ignore[arg-type]
        errors.append(err_m)
        verified_errors[matched.id] = err_m
        per_point.append(
            {"gt_id": gt.id, "det_id": matched.id, "error_m": round(err_m, 3)}
        )

    updated = [
        d.model_copy(
            update={
                "coord_status": CoordStatus.VERIFIED,
                "coord_reason": f"{d.coord_reason} (verified against ground truth)",
                "ground_truth_error_m": round(verified_errors[d.id], 3),
            }
        )
        if d.id in verified_errors
        else d
        for d in detections
    ]

    mean_e = statistics.mean(errors)
    med_e = statistics.median(errors)
    rmse_e = math.sqrt(sum(e * e for e in errors) / len(errors))
    max_e = max(errors)
    within = (sum(1 for e in errors if e <= target_error_m) / len(errors)) * 100.0

    return (
        GeorefEvaluationResult(
            evaluated=True,
            matched_count=len(errors),
            target_error_m=target_error_m,
            mean_error_m=round(mean_e, 2),
            median_error_m=round(med_e, 2),
            rmse_m=round(rmse_e, 2),
            max_error_m=round(max_e, 2),
            pct_within_10m=round(within, 1),
            meets_target=mean_e <= target_error_m,
            per_point_errors=per_point,
            status_label="Measured against ground truth",
            note=f"Evaluated on {len(errors)} ground-truth checkpoint(s).",
            data_origin=data_origin,
        ),
        updated,
    )
