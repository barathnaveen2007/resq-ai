"""Unit tests for Lane B ingestion validators and metadata parsers."""

from pathlib import Path

from ingest.metadata_parser import parse_dji_srt, parse_metadata_csv, parse_metadata_json
from ingest.validators import (
    safe_upload_filename,
    validate_geojson_bytes,
    validate_ground_truth_bytes,
    validate_image_file,
    validate_video_file,
)


def test_safe_upload_filename_removes_paths_and_reserved_names():
    assert safe_upload_filename(r"..\..\outside.jpg") == "outside.jpg"
    assert safe_upload_filename("../../outside.jpg") == "outside.jpg"
    assert safe_upload_filename("CON.jpg") == "upload_CON.jpg"
    assert safe_upload_filename("..") == "upload"


def test_validate_image_and_video():
    ok, _, img = validate_image_file("sample_data/sample_post_flood.jpg")
    assert ok and img is not None

    bad_ok, msg, _ = validate_image_file(b"not-an-image", "corrupt.jpg")
    assert not bad_ok and "corrupted" in msg.lower()

    v_ok, _, info = validate_video_file("sample_data/sample_uav_clip.mp4")
    assert v_ok and info["frame_count"] > 0


def test_validate_geojson_and_ground_truth():
    raw_gj = Path("sample_data/sample_infrastructure.geojson").read_bytes()
    ok, _, gj = validate_geojson_bytes(raw_gj)
    assert ok and gj["type"] == "FeatureCollection"

    raw_gt = Path("sample_data/sample_ground_truth.csv").read_bytes()
    gt_ok, _, rows = validate_ground_truth_bytes(raw_gt, "sample_ground_truth.csv")
    assert gt_ok and len(rows) == 2


def test_parse_srt_and_json_metadata():
    srt = Path("sample_data/sample_uav_clip.srt").read_text(encoding="utf-8")
    frames = parse_dji_srt(srt, "sample_uav_clip.mp4")
    assert len(frames) == 2
    assert frames[0].lat == 13.011
    assert "intrinsics" in frames[0].missing_fields

    meta_json = Path("sample_data/sample_metadata.json").read_bytes()
    jframes = parse_metadata_json(meta_json)
    assert len(jframes) == 2
    pose, missing = jframes[0].to_pose_if_complete()
    assert pose is not None and missing == []


def test_parse_navic_constellation_metadata_from_json_and_csv():
    json_frames = parse_metadata_json(
        '{"source_file":"uav.jpg","gnss_constellations":["GPS","NavIC"]}'
    )
    assert json_frames[0].gnss_constellations == ["GPS", "NavIC"]

    csv_frames = parse_metadata_csv(
        "source_file,gnss_constellations\nuav.jpg,\"GPS; NavIC\"\n"
    )
    assert csv_frames[0].gnss_constellations == ["GPS", "NavIC"]
