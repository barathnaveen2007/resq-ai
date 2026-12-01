"""Unit tests for Pydantic schema contracts and coordinate integrity invariants."""

import pytest
from pydantic import ValidationError

from agents.schemas import (
    CameraIntrinsics,
    CoordStatus,
    DataOrigin,
    DetectionRecord,
    SeverityLevel,
    UAVPose,
    FrameMetadata,
)


def test_detection_unavailable_requires_null_coords():
    with pytest.raises(ValidationError):
        DetectionRecord(
            id="det-1",
            source_file="frame0.jpg",
            frame_index=0,
            timestamp="2026-12-01T09:00:00Z",
            class_name="person",
            confidence=0.9,
            bbox_xyxy=[10.0, 20.0, 50.0, 80.0],
            lat=13.0827,
            lon=80.2707,
            coord_status=CoordStatus.UNAVAILABLE,
            coord_reason="Missing GNSS",
            data_origin=DataOrigin.REAL,
        )


def test_detection_unavailable_requires_reason():
    with pytest.raises(ValidationError):
        DetectionRecord(
            id="det-2",
            source_file="frame0.jpg",
            frame_index=0,
            timestamp="2026-12-01T09:00:00Z",
            class_name="person",
            confidence=0.9,
            bbox_xyxy=[10.0, 20.0, 50.0, 80.0],
            lat=None,
            lon=None,
            coord_status=CoordStatus.UNAVAILABLE,
            coord_reason="   ",
            data_origin=DataOrigin.REAL,
        )


def test_detection_estimated_requires_coords():
    with pytest.raises(ValidationError):
        DetectionRecord(
            id="det-3",
            source_file="frame0.jpg",
            frame_index=0,
            timestamp="2026-12-01T09:00:00Z",
            class_name="vehicle",
            confidence=0.82,
            bbox_xyxy=[0.0, 0.0, 10.0, 10.0],
            lat=None,
            lon=None,
            coord_status=CoordStatus.ESTIMATED,
            coord_reason="",
            data_origin=DataOrigin.REAL,
        )


def test_valid_detection_alias_serialization():
    rec = DetectionRecord(
        id="det-4",
        source_file="uav.jpg",
        frame_index=1,
        timestamp="2026-12-01T09:00:01Z",
        **{"class": "person"},
        confidence=0.91,
        bbox_xyxy=[100.0, 100.0, 140.0, 180.0],
        lat=13.0827,
        lon=80.2707,
        alt=120.0,
        coord_status=CoordStatus.ESTIMATED,
        coord_reason="Ray-plane intersection using UAV GNSS & orientation",
        est_error_m=3.4,
        data_origin=DataOrigin.REAL,
    )
    dumped = rec.model_dump(by_alias=True)
    assert dumped["class"] == "person"
    assert dumped["coord_status"] == CoordStatus.ESTIMATED


def test_frame_metadata_missing_fields_detected():
    meta = FrameMetadata(source_file="test.jpg", lat=13.08, lon=80.27)
    pose, missing = meta.to_pose_if_complete()
    assert pose is None
    assert "alt_m" in missing
    assert "intrinsics" in missing


def test_frame_metadata_requires_ground_elevation_to_convert_receiver_msl_altitude():
    metadata = FrameMetadata(
        source_file="receiver.nmea",
        lat=13.08,
        lon=80.27,
        gnss_altitude_m=108.5,
        altitude_reference="MSL",
    )

    pose, missing = metadata.to_pose_if_complete()

    assert pose is None
    assert "alt_m" in missing

    metadata.ground_elevation_m = 8.5
    metadata.yaw_deg = 0.0
    metadata.pitch_deg = -90.0
    metadata.roll_deg = 0.0
    metadata.intrinsics = CameraIntrinsics(
        fx=900,
        fy=900,
        cx=640,
        cy=360,
        image_width=1280,
        image_height=720,
    )
    pose, missing = metadata.to_pose_if_complete()
    assert pose is not None and missing == []
    assert pose.alt_m == 100.0
    assert pose.alt_asl_m == 108.5
