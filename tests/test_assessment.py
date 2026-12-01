"""Unit tests for Lane C flood heuristic, change detection, and severity scoring."""

from pathlib import Path

from agents.schemas import CoordStatus, DataOrigin, DetectionRecord, SeverityLevel
from assessment.change_detection import detect_temporal_change
from assessment.damage_scorer import assess_damage
from assessment.flood_heuristic import estimate_flood_extent


def test_flood_heuristic_post_exceeds_pre(tmp_path: Path):
    pre_flood, _ = estimate_flood_extent("sample_data/sample_pre_disaster.jpg", output_dir=tmp_path)
    post_flood, mask = estimate_flood_extent("sample_data/sample_post_flood.jpg", output_dir=tmp_path)
    assert post_flood.flooded_area_pct > pre_flood.flooded_area_pct
    assert mask is not None


def test_temporal_change_single_vs_dual(tmp_path: Path):
    single = detect_temporal_change(None, "sample_data/sample_post_flood.jpg", output_dir=tmp_path)
    assert single.available is False

    dual = detect_temporal_change(
        "sample_data/sample_pre_disaster.jpg",
        "sample_data/sample_post_flood.jpg",
        output_dir=tmp_path,
    )
    assert dual.available is True
    assert dual.changed_area_pct is not None and dual.changed_area_pct > 0


def test_severity_scorer_evidence_sum(tmp_path: Path):
    flood, mask = estimate_flood_extent("sample_data/sample_post_flood.jpg", output_dir=tmp_path)
    dets = [
        DetectionRecord(
            id="d1",
            source_file="sample_post_flood.jpg",
            frame_index=0,
            timestamp="2026-12-01T08:15:00Z",
            **{"class": "person"},
            confidence=0.9,
            bbox_xyxy=[625.0, 328.0, 656.0, 388.0],
            coord_status=CoordStatus.UNAVAILABLE,
            coord_reason="Test",
            data_origin=DataOrigin.SAMPLE,
        )
    ]
    res = assess_damage(dets, flood_assessment=flood, flood_mask=mask)
    assert res.severity_level in (SeverityLevel.LOW, SeverityLevel.MODERATE, SeverityLevel.HIGH, SeverityLevel.CRITICAL)
    contrib_sum = round(sum(f.contribution for f in res.evidence_table), 2)
    assert abs(contrib_sum - res.severity_score) <= 0.05
