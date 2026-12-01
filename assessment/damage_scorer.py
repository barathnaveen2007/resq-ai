"""Transparent weighted disaster severity scoring with evidence table."""

from __future__ import annotations

from typing import Optional

import numpy as np

import config
from agents.schemas import (
    ChangeDetectionResult,
    DamageAssessmentResult,
    DataOrigin,
    DetectionRecord,
    FloodAssessment,
    SeverityFactor,
    SeverityLevel,
)


def _score_to_level(score: float) -> SeverityLevel:
    if score >= 75.0:
        return SeverityLevel.CRITICAL
    if score >= 50.0:
        return SeverityLevel.HIGH
    if score >= 25.0:
        return SeverityLevel.MODERATE
    return SeverityLevel.LOW


def assess_damage(
    detections: list[DetectionRecord],
    flood_assessment: Optional[FloodAssessment] = None,
    change_detection: Optional[ChangeDetectionResult] = None,
    flood_mask: Optional[np.ndarray] = None,
) -> DamageAssessmentResult:
    """Compute transparent weighted severity score and evidence table."""
    flood_pct = flood_assessment.flooded_area_pct if flood_assessment else 0.0
    people = [d for d in detections if d.class_name == "person"]
    vehicles = [d for d in detections if d.class_name == "vehicle"]
    buildings = [d for d in detections if d.class_name == "building"]

    hazard_ids: list[str] = []
    if flood_mask is not None and flood_mask.size > 0:
        mh, mw = flood_mask.shape[:2]
        for d in detections:
            x1, y1, x2, y2 = [int(round(v)) for v in d.bbox_xyxy]
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(mw, x2), min(mh, y2)
            if x2 > x1 and y2 > y1 and np.any(flood_mask[y1:y2, x1:x2] > 0):
                hazard_ids.append(d.id)
    elif flood_pct >= 15.0:
        hazard_ids = [d.id for d in detections]

    p_haz = sum(1 for d in people if d.id in hazard_ids) if hazard_ids else len(people)
    v_haz = sum(1 for d in vehicles if d.id in hazard_ids) if hazard_ids else len(vehicles)
    b_aff = sum(1 for d in buildings if d.id in hazard_ids) if hazard_ids else len(buildings)

    w = config.SEVERITY_WEIGHTS
    factors = [
        (
            "flood_coverage",
            "Estimated Flood Extent",
            f"{flood_pct:.1f}%",
            min(100.0, flood_pct * 1.5),
            w["flood_coverage"],
            "RGB HSV water heuristic (ESTIMATED)",
        ),
        (
            "people_in_hazard",
            "People in Hazard Zone",
            str(p_haz),
            min(100.0, p_haz * 35.0),
            w["people_in_hazard"],
            f"{len(people)} total person detection(s)",
        ),
        (
            "vehicles_in_hazard",
            "Vehicles in Hazard Zone",
            str(v_haz),
            min(100.0, v_haz * 25.0),
            w["vehicles_in_hazard"],
            f"{len(vehicles)} total vehicle detection(s)",
        ),
        (
            "buildings_affected",
            "Affected Buildings",
            str(b_aff),
            min(100.0, b_aff * 20.0),
            w["buildings_affected"],
            "Requires custom aerial weights if COCO active",
        ),
        (
            "temporal_change",
            "Pre/Post Surface Change",
            f"{change_detection.changed_area_pct:.1f}%"
            if change_detection and change_detection.available and change_detection.changed_area_pct is not None
            else "N/A",
            min(100.0, (change_detection.changed_area_pct or 0.0) * 1.5)
            if change_detection and change_detection.available
            else 0.0,
            w["temporal_change"],
            "Two-timestamp delta" if change_detection and change_detection.available else "Single timestamp",
        ),
    ]

    evidence_table: list[SeverityFactor] = []
    total_score = 0.0
    for fid, label, raw_val, norm, weight, notes in factors:
        contrib = round(norm * weight, 2)
        total_score += contrib
        evidence_table.append(
            SeverityFactor(
                factor_id=fid,
                factor=label,
                raw_value=raw_val,
                normalized_score=round(norm, 2),
                weight=weight,
                contribution=contrib,
                notes=notes,
            )
        )

    total_score = round(min(100.0, total_score), 2)
    level = _score_to_level(total_score)

    return DamageAssessmentResult(
        severity_score=total_score,
        severity_level=level,
        affected_buildings_count=b_aff,
        people_in_hazard_count=p_haz,
        vehicles_in_hazard_count=v_haz,
        hazard_detection_ids=hazard_ids,
        flood_assessment=flood_assessment,
        change_detection=change_detection,
        evidence_table=evidence_table,
        summary=f"{level.value} severity ({total_score:.1f}/100): {flood_pct:.1f}% estimated flood, {p_haz} people & {v_haz} vehicles in hazard.",
        data_origin=DataOrigin.ESTIMATED,
    )
