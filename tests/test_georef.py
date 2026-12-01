"""Unit tests for Lane B ray-plane georeferencing, missing-metadata honesty, and accuracy eval."""

from agents.schemas import (
    CameraIntrinsics,
    CoordStatus,
    DataOrigin,
    DetectionRecord,
    FrameMetadata,
    GroundTruthPoint,
    UAVPose,
)
from geo.eval_accuracy import evaluate_georeferencing, geodesic_distance_m
from geo.georef import enu_to_wgs84, georeference_detections, pixel_to_ground_enu


def test_nadir_principal_point_maps_directly_below_uav():
    pose = UAVPose(lat=13.0110, lon=80.2420, alt_m=100.0, yaw_deg=0.0, pitch_deg=-90.0, roll_deg=0.0)
    intr = CameraIntrinsics(fx=900.0, fy=900.0, cx=640.0, cy=360.0, image_width=1280, image_height=720)
    enu = pixel_to_ground_enu(640.0, 360.0, pose, intr)
    assert enu is not None
    assert abs(enu[0]) < 1e-6 and abs(enu[1]) < 1e-6
    lat, lon = enu_to_wgs84(enu[0], enu[1], pose.lat, pose.lon)
    assert geodesic_distance_m(pose.lat, pose.lon, lat, lon) < 0.01


def test_missing_metadata_returns_unavailable():
    det = DetectionRecord(
        id="det-missing",
        source_file="no_meta.jpg",
        frame_index=0,
        timestamp="2026-12-01T09:00:00Z",
        **{"class": "person"},
        confidence=0.88,
        bbox_xyxy=[100.0, 100.0, 140.0, 160.0],
        coord_status=CoordStatus.UNAVAILABLE,
        coord_reason="Pending",
        data_origin=DataOrigin.REAL,
    )
    out = georeference_detections([det], [FrameMetadata(source_file="no_meta.jpg", lat=13.01)])
    assert out[0].coord_status == CoordStatus.UNAVAILABLE
    assert out[0].lat is None and out[0].lon is None


def test_accuracy_evaluation_with_and_without_ground_truth():
    det = DetectionRecord(
        id="det-1",
        source_file="f.jpg",
        frame_index=0,
        timestamp="2026-12-01T09:00:00Z",
        **{"class": "person"},
        confidence=0.9,
        bbox_xyxy=[620.0, 340.0, 660.0, 380.0],
        lat=13.01100,
        lon=80.24200,
        coord_status=CoordStatus.ESTIMATED,
        coord_reason="Estimated",
        data_origin=DataOrigin.REAL,
    )
    no_gt, _ = evaluate_georeferencing([det], [])
    assert no_gt.evaluated is False
    assert no_gt.status_label == "Not evaluated"

    gt = [GroundTruthPoint(id="gt-1", target_detection_id="det-1", lat=13.01102, lon=80.24200)]
    res, updated = evaluate_georeferencing([det], gt, target_error_m=10.0)
    assert res.evaluated is True
    assert res.mean_error_m is not None and res.mean_error_m < 5.0
    assert res.meets_target is True
    assert updated[0].coord_status == CoordStatus.VERIFIED
