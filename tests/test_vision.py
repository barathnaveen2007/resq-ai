"""Unit tests for Lane A Vision (YOLO, ONNX export/runtime, honest aerial guard)."""

from pathlib import Path
import numpy as np

from agents.schemas import DataOrigin
from vision.detector import (
    DisasterDetector,
    add_simulated_building_demo_markers,
    build_simulated_demo_vision,
)
from vision.onnx_edge import benchmark_onnx_fps, export_to_onnx, infer_onnx_image


def test_coco_model_does_not_fake_aerial_buildings(tmp_path: Path):
    det = DisasterDetector()
    assert det.can_detect_aerial_buildings is False
    assert "aerial buildings require custom" in det.capability_notice.lower()

    summary, out_img = det.detect_image(
        "sample_data/sample_post_flood.jpg",
        data_origin=DataOrigin.SAMPLE,
        output_dir=tmp_path,
    )
    assert summary.total_frames_processed == 1
    assert out_img is not None and out_img.exists()
    assert summary.counts_by_class.get("building", 0) == 0


def test_video_detection_and_missing_file_graceful(tmp_path: Path):
    det = DisasterDetector()
    summary, out_vid = det.detect_video(
        "sample_data/sample_uav_clip.mp4",
        frame_stride=5,
        data_origin=DataOrigin.SAMPLE,
        output_dir=tmp_path,
    )
    assert summary.total_frames_processed >= 1
    assert summary.inference_fps > 0
    assert out_vid is not None and out_vid.exists()

    bad_summary, bad_out = det.detect_image("nonexistent_file.jpg", output_dir=tmp_path)
    assert bad_out is None
    assert len(bad_summary.warnings) >= 1


def test_simulated_demo_detections_are_marked_and_annotated(tmp_path: Path):
    import cv2

    image_path = tmp_path / "demo.jpg"
    assert cv2.imwrite(str(image_path), np.zeros((200, 300, 3), dtype=np.uint8))

    summary = build_simulated_demo_vision(image_path, output_dir=tmp_path)

    assert summary.data_origin == DataOrigin.SIMULATED
    assert summary.counts_by_class == {"person": 3, "vehicle": 2, "building": 4}
    assert all(record.data_origin == DataOrigin.SIMULATED for record in summary.detections)
    assert summary.annotated_media_path is not None
    assert Path(summary.annotated_media_path).exists()
    assert any("not model predictions" in warning for warning in summary.warnings)


def test_unsupported_building_class_gets_explicit_simulated_markers(tmp_path: Path):
    import cv2

    from agents.schemas import VisionSummary

    image_path = tmp_path / "buildings.jpg"
    assert cv2.imwrite(str(image_path), np.zeros((200, 300, 3), dtype=np.uint8))

    summary = add_simulated_building_demo_markers(
        VisionSummary(counts_by_class={"person": 2}, can_detect_aerial_buildings=False),
        image_path,
        output_dir=tmp_path,
    )

    assert summary.counts_by_class == {"person": 2, "building": 4}
    assert all(
        record.data_origin == DataOrigin.SIMULATED
        and record.class_name == "building"
        for record in summary.detections
    )
    assert summary.annotated_media_path is not None
    assert Path(summary.annotated_media_path).exists()


def test_onnx_inference_decodes_channel_first_output_and_scales_boxes(tmp_path: Path):
    class Input:
        name = "images"
        shape = [1, 3, 100, 100]

    class Session:
        def get_inputs(self):
            return [Input()]

        def get_modelmeta(self):
            class ModelMetadata:
                custom_metadata_map = {"names": "{0: 'person'}"}

            return ModelMetadata()

        def run(self, _outputs, _inputs):
            return [np.array([[[50.0], [50.0], [20.0], [10.0], [0.9]]], dtype=np.float32)]

    model_path = tmp_path / "model.onnx"
    model_path.touch()
    predictions = infer_onnx_image(
        model_path,
        np.zeros((100, 200, 3), dtype=np.uint8),
        imgsz=640,
        session=Session(),
    )

    assert len(predictions) == 1
    assert predictions[0]["class_id"] == 0
    assert predictions[0]["bbox_xyxy"] == [80.0, 45.0, 120.0, 55.0]


def test_onnx_export_and_inference(tmp_path: Path):
    onnx_out = tmp_path / "test_yolo.onnx"
    exported, msg = export_to_onnx(output_path=onnx_out, imgsz=320)
    assert exported is not None and exported.exists(), msg

    bench = benchmark_onnx_fps(exported, imgsz=320, runs=2)
    assert bench["ok"] is True
    assert bench["fps"] > 0

    dummy_bgr = np.zeros((320, 320, 3), dtype=np.uint8)
    preds = infer_onnx_image(exported, dummy_bgr, imgsz=320)
    assert isinstance(preds, list)

    detector = DisasterDetector(model_path=str(exported), backend="onnx")
    assert detector.is_ready
    image_path = tmp_path / "onnx_input.jpg"
    import cv2

    assert cv2.imwrite(str(image_path), dummy_bgr)
    image_summary, annotated_image = detector.detect_image(
        image_path, imgsz=640, output_dir=tmp_path
    )
    assert image_summary.backend == "onnxruntime-cpu"
    assert image_summary.total_frames_processed == 1
    assert annotated_image is not None and annotated_image.exists()

    video_summary, annotated_video = detector.detect_video(
        "sample_data/sample_uav_clip.mp4",
        frame_stride=5,
        output_dir=tmp_path,
    )
    assert video_summary.backend == "onnxruntime-cpu"
    assert video_summary.total_frames_processed >= 1
    assert annotated_video is not None and annotated_video.exists()
