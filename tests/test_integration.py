"""Sample-data integration test for the end-to-end assessment pipeline."""

from pathlib import Path

from agents.orchestrator import AgentOrchestrator
from agents.schemas import DataOrigin, GroundTruthPoint
from assessment.change_detection import detect_temporal_change
from assessment.damage_scorer import assess_damage
from assessment.flood_heuristic import estimate_flood_extent
from geo.eval_accuracy import evaluate_georeferencing
from geo.georef import georeference_detections
from geo.spatial_analysis import analyze_geospatial
from ingest.metadata_parser import parse_metadata_json
from ingest.validators import validate_geojson_bytes, validate_ground_truth_bytes
from vision.detector import DisasterDetector


def test_sample_image_runs_through_assessment_pipeline(tmp_path: Path):
    sample_dir = Path("sample_data")
    image_path = sample_dir / "sample_post_flood.jpg"
    vision, _ = DisasterDetector().detect_image(
        image_path,
        output_dir=tmp_path,
        data_origin=DataOrigin.SAMPLE,
    )

    metadata = parse_metadata_json((sample_dir / "sample_metadata.json").read_bytes())
    assert metadata
    vision = vision.model_copy(
        update={"detections": georeference_detections(vision.detections, metadata)}
    )

    gt_ok, _, gt_rows = validate_ground_truth_bytes(
        (sample_dir / "sample_ground_truth.csv").read_bytes(),
        "sample_ground_truth.csv",
    )
    assert gt_ok and gt_rows is not None
    georef_eval, detections = evaluate_georeferencing(
        vision.detections,
        [GroundTruthPoint(**row) for row in gt_rows],
        data_origin=DataOrigin.SAMPLE,
    )
    vision = vision.model_copy(update={"detections": detections})

    pose, _ = metadata[0].to_pose_if_complete()
    intrinsics = metadata[0].intrinsics
    flood, flood_mask = estimate_flood_extent(
        image_path,
        uav_pose=pose,
        intrinsics=intrinsics,
        output_dir=tmp_path,
        data_origin=DataOrigin.SAMPLE,
    )
    change = detect_temporal_change(
        sample_dir / "sample_pre_disaster.jpg",
        image_path,
        output_dir=tmp_path,
    )
    damage = assess_damage(
        vision.detections,
        flood_assessment=flood,
        change_detection=change,
        flood_mask=flood_mask,
    )

    geo_ok, _, geojson = validate_geojson_bytes(
        (sample_dir / "sample_infrastructure.geojson").read_bytes(),
        "sample_infrastructure.geojson",
    )
    assert geo_ok and geojson is not None
    geospatial = analyze_geospatial(
        geojson,
        vision.detections,
        flood.flood_polygons_geojson,
        using_sample=True,
    )
    plan = AgentOrchestrator(use_llm=False).run(
        vision,
        georef_eval,
        damage,
        geospatial,
    )

    assert vision.data_origin == DataOrigin.SAMPLE
    assert flood.flooded_area_pct >= 0
    assert change.available
    assert damage.evidence_table
    assert geospatial.using_sample_data
    assert len(plan.trace_log) == 6
    assert plan.recommendations
