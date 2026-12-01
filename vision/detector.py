"""Ultralytics YOLO & ONNX disaster object detector with honest aerial-building guard."""

from __future__ import annotations

import time
from datetime import datetime, timezone
import math
from pathlib import Path
from typing import Callable, Optional

import cv2
import numpy as np

import config
from agents.schemas import CoordStatus, DataOrigin, DetectionRecord, VisionSummary
from vision.onnx_edge import infer_onnx_image, load_onnx_session, resolve_yolo_weights

COCO_VEHICLE_CLASSES = {"car", "truck", "bus", "motorcycle", "bicycle"}
BUILDING_KEYWORDS = {"building", "house", "structure", "rooftop"}

CLASS_COLORS = {
    "person": (61, 165, 255),   # BGR-ish info/amber
    "vehicle": (31, 195, 255),
    "building": (122, 212, 46),
}


def _map_class_name(raw_name: str, allow_buildings: bool) -> Optional[str]:
    low = raw_name.strip().lower()
    if low == "person":
        return "person"
    if low in COCO_VEHICLE_CLASSES or low == "vehicle":
        return "vehicle"
    if allow_buildings and any(k in low for k in BUILDING_KEYWORDS):
        return "building"
    return None


def _draw_detections(frame: np.ndarray, records: list[DetectionRecord]) -> np.ndarray:
    annotated = frame.copy()
    for rec in records:
        x1, y1, x2, y2 = [int(round(v)) for v in rec.bbox_xyxy]
        color = CLASS_COLORS.get(rec.class_name, (230, 230, 230))
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
        origin_label = " SIM" if rec.data_origin == DataOrigin.SIMULATED else ""
        label = f"{rec.class_name}{origin_label} {rec.confidence:.2f}"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
        cv2.rectangle(annotated, (x1, max(0, y1 - th - 8)), (x1 + tw + 6, y1), color, -1)
        cv2.putText(
            annotated,
            label,
            (x1 + 3, max(12, y1 - 4)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (10, 15, 25),
            1,
            cv2.LINE_AA,
        )
    return annotated


def build_simulated_demo_vision(
    image_path: str | Path, output_dir: str | Path | None = None
) -> VisionSummary:
    """Create clearly labelled demo-only detections when no model is available."""
    p = Path(image_path)
    frame = cv2.imread(str(p))
    if frame is None:
        raise ValueError(f"Could not read image for simulated demo detections: {p.name}")

    height, width = frame.shape[:2]
    boxes = [
        ("person", 0.12, 0.20, 0.22, 0.48),
        ("person", 0.43, 0.17, 0.53, 0.45),
        ("person", 0.72, 0.23, 0.82, 0.51),
        ("vehicle", 0.24, 0.57, 0.44, 0.73),
        ("vehicle", 0.57, 0.59, 0.82, 0.77),
        ("building", 0.04, 0.06, 0.28, 0.28),
        ("building", 0.34, 0.04, 0.61, 0.25),
        ("building", 0.67, 0.04, 0.95, 0.28),
        ("building", 0.04, 0.76, 0.31, 0.97),
    ]
    timestamp = datetime.now(timezone.utc).isoformat()
    records = [
        DetectionRecord(
            id=f"demo-{index:02d}",
            source_file=p.name,
            timestamp=timestamp,
            timestamp_source="inference",
            class_name=class_name,
            confidence=0.5,
            bbox_xyxy=[
                round(x1 * width, 2),
                round(y1 * height, 2),
                round(x2 * width, 2),
                round(y2 * height, 2),
            ],
            coord_status=CoordStatus.UNAVAILABLE,
            coord_reason="Simulated demo detection; no model was available.",
            data_origin=DataOrigin.SIMULATED,
        )
        for index, (class_name, x1, y1, x2, y2) in enumerate(boxes, start=1)
    ]

    overlay = frame.copy()
    affected_zone = np.array(
        [
            [int(width * 0.08), int(height * 0.66)],
            [int(width * 0.94), int(height * 0.58)],
            [int(width * 0.96), int(height * 0.95)],
            [int(width * 0.12), int(height * 0.96)],
        ],
        dtype=np.int32,
    )
    cv2.fillPoly(overlay, [affected_zone], (40, 45, 220))
    annotated = cv2.addWeighted(overlay, 0.22, frame, 0.78, 0)
    annotated = _draw_detections(annotated, records)
    cv2.putText(
        annotated,
        "SIMULATED AFFECTED ZONE",
        (max(8, int(width * 0.08)), max(22, int(height * 0.70))),
        cv2.FONT_HERSHEY_SIMPLEX,
        max(0.45, min(width, height) / 900),
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )

    out_dir = Path(output_dir) if output_dir else config.ANNOTATED_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"demo_annotated_{p.stem}.jpg"
    if not cv2.imwrite(str(out_path), annotated):
        raise OSError(f"Could not write simulated demo annotation: {out_path}")

    return VisionSummary(
        total_frames_processed=1,
        backend="simulated-demo",
        model_name="demo-fallback",
        capability_notice="SIMULATED demo boxes shown because no detection model was available.",
        counts_by_class={"person": 3, "vehicle": 2, "building": 4},
        annotated_media_path=str(out_path),
        detections=records,
        data_origin=DataOrigin.SIMULATED,
        warnings=["SIMULATED demo detections; these are not model predictions."],
    )


def add_simulated_building_demo_markers(
    vision: VisionSummary,
    image_path: str | Path,
    output_dir: str | Path | None = None,
) -> VisionSummary:
    """Add visibly simulated building markers when active weights lack that class."""
    if vision.can_detect_aerial_buildings:
        return vision

    p = Path(image_path)
    frame = cv2.imread(str(p))
    if frame is None:
        raise ValueError(f"Could not read image for simulated building markers: {p.name}")
    height, width = frame.shape[:2]
    timestamp = datetime.now(timezone.utc).isoformat()
    boxes = [
        (0.04, 0.06, 0.28, 0.28),
        (0.34, 0.04, 0.61, 0.25),
        (0.67, 0.04, 0.95, 0.28),
        (0.04, 0.76, 0.31, 0.97),
    ]
    buildings = [
        DetectionRecord(
            id=f"demo-building-{index:02d}",
            source_file=p.name,
            timestamp=timestamp,
            timestamp_source="inference",
            class_name="building",
            confidence=0.5,
            bbox_xyxy=[
                round(x1 * width, 2),
                round(y1 * height, 2),
                round(x2 * width, 2),
                round(y2 * height, 2),
            ],
            coord_status=CoordStatus.UNAVAILABLE,
            coord_reason="Simulated building demo marker; active weights do not detect aerial buildings.",
            data_origin=DataOrigin.SIMULATED,
        )
        for index, (x1, y1, x2, y2) in enumerate(boxes, start=1)
    ]
    records = [*vision.detections, *buildings]
    out_dir = Path(output_dir) if output_dir else config.ANNOTATED_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"annotated_{p.stem}_demo_buildings.jpg"
    if not cv2.imwrite(str(out_path), _draw_detections(frame, records)):
        raise OSError(f"Could not write simulated building annotations: {out_path}")

    counts = dict(vision.counts_by_class)
    counts["building"] = len(buildings)
    warnings = [
        *vision.warnings,
        "SIMULATED building demo markers; active weights cannot detect aerial buildings.",
    ]
    return vision.model_copy(
        update={
            "counts_by_class": counts,
            "annotated_media_path": str(out_path),
            "detections": records,
            "capability_notice": (
                "People/vehicles use model predictions; building boxes are simulated demo markers."
            ),
            "warnings": warnings,
        }
    )


class DisasterDetector:
    """Detect supported disaster classes with Ultralytics or ONNX Runtime CPU."""

    def __init__(self, model_path: str | None = None, backend: str = "ultralytics") -> None:
        if backend not in {"ultralytics", "onnx"}:
            raise ValueError(f"Unsupported vision backend: {backend}")
        self.backend = backend
        self.model_path_str = model_path or (
            config.ONNX_MODEL_PATH
            if backend == "onnx"
            else config.AERIAL_MODEL_PATH or config.YOLO_MODEL_PATH
        )
        self.model = None
        self.onnx_session = None
        self.class_names: dict[int, str] = {}
        self.load_error: Optional[str] = None
        self.can_detect_aerial_buildings: bool = False
        self.backend_name = "onnxruntime-cpu" if backend == "onnx" else "ultralytics"
        self.capability_notice: str = (
            "Standard COCO model detects people and vehicles; aerial buildings require custom aerial weights. Never faking buildings."
        )
        self._load_model()

    @property
    def is_ready(self) -> bool:
        if self.backend == "ultralytics":
            return self.model is not None
        return self.onnx_session is not None

    def _load_model(self) -> None:
        if self.backend == "onnx":
            try:
                self.onnx_session, self.class_names = load_onnx_session(self.model_path_str)
                self.backend_name = "onnxruntime-cpu"
                if any(
                    any(keyword in name.lower() for keyword in BUILDING_KEYWORDS)
                    for name in self.class_names.values()
                ):
                    self.can_detect_aerial_buildings = True
                    self.capability_notice = (
                        "ONNX model includes aerial-building classes; detection capability depends on model training."
                    )
                else:
                    self.capability_notice = (
                        "ONNX Runtime CPU model detects supported people and vehicle classes; "
                        "aerial buildings require custom aerial weights."
                    )
            except Exception as exc:
                self.load_error = f"Failed to load ONNX model ({self.model_path_str}): {exc}"
            return

        try:
            from ultralytics import YOLO

            resolved = resolve_yolo_weights(self.model_path_str)
            self.model = YOLO(str(resolved))
            names = [str(v).lower() for v in getattr(self.model, "names", {}).values()]
            if any(any(k in n for k in BUILDING_KEYWORDS) for n in names):
                self.can_detect_aerial_buildings = True
                self.capability_notice = (
                    "Custom aerial weights active: people, vehicles, and buildings enabled."
                )
        except Exception as exc:
            self.load_error = f"Failed to load YOLO model ({self.model_path_str}): {exc}"
            self.model = None

    def _infer_frame(
        self,
        frame_bgr: np.ndarray,
        source_file: str,
        frame_index: int,
        timestamp: str,
        imgsz: int,
        conf: float,
        iou: float,
        data_origin: DataOrigin,
        id_prefix: str,
    ) -> list[DetectionRecord]:
        records: list[DetectionRecord] = []
        if self.backend == "onnx":
            if self.onnx_session is None:
                return records
            predictions = infer_onnx_image(
                self.model_path_str,
                frame_bgr,
                conf=conf,
                iou=iou,
                imgsz=imgsz,
                session=self.onnx_session,
            )
            detections = [
                (
                    idx,
                    self.class_names.get(
                        int(prediction["class_id"]), str(prediction["class_id"])
                    ),
                    prediction["bbox_xyxy"],
                    prediction["confidence"],
                )
                for idx, prediction in enumerate(predictions)
            ]
        else:
            if self.model is None:
                return records
            results = self.model.predict(
                source=frame_bgr, imgsz=imgsz, conf=conf, iou=iou, verbose=False
            )
            if not results:
                return records
            res = results[0]
            names = getattr(res, "names", {}) or {}
            boxes = getattr(res, "boxes", None)
            if boxes is None:
                return records
            detections = [
                (
                    idx,
                    str(names.get(int(box.cls[0].item()), int(box.cls[0].item()))),
                    [round(float(v), 2) for v in box.xyxy[0].tolist()],
                    round(float(box.conf[0].item()), 4),
                )
                for idx, box in enumerate(boxes)
            ]

        for idx, raw_name, xyxy, score in detections:
            mapped = _map_class_name(raw_name, self.can_detect_aerial_buildings)
            if mapped is None:
                continue
            records.append(
                DetectionRecord(
                    id=f"{id_prefix}-f{frame_index}-d{idx}",
                    source_file=source_file,
                    frame_index=frame_index,
                    timestamp=timestamp,
                    **{"class": mapped},
                    confidence=score,
                    bbox_xyxy=[round(float(value), 2) for value in xyxy],
                    lat=None,
                    lon=None,
                    alt=None,
                    coord_status=CoordStatus.UNAVAILABLE,
                    coord_reason="Pending georeferencing stage",
                    data_origin=data_origin,
                )
            )
        return records

    def detect_image(
        self,
        image_path: str | Path,
        imgsz: int = config.DEFAULT_IMGSZ,
        conf: float = config.DEFAULT_CONF_THRESHOLD,
        iou: float = config.DEFAULT_IOU_THRESHOLD,
        frame_index: int = 0,
        timestamp: str | None = None,
        data_origin: DataOrigin = DataOrigin.REAL,
        output_dir: str | Path | None = None,
        source_filename: str | None = None,
    ) -> tuple[VisionSummary, Optional[Path]]:
        p = Path(image_path)
        ts = timestamp or datetime.now(timezone.utc).isoformat()
        if not self.is_ready:
            return (
                VisionSummary(
                    model_name=self.model_path_str,
                    can_detect_aerial_buildings=self.can_detect_aerial_buildings,
                    capability_notice=self.capability_notice,
                    data_origin=data_origin,
                    warnings=[self.load_error or "Model not loaded"],
                ),
                None,
            )
        frame = cv2.imread(str(p))
        if frame is None:
            return (
                VisionSummary(
                    model_name=self.model_path_str,
                    can_detect_aerial_buildings=self.can_detect_aerial_buildings,
                    capability_notice=self.capability_notice,
                    data_origin=data_origin,
                    warnings=[f"Could not read image: {p.name}"],
                ),
                None,
            )

        t0 = time.perf_counter()
        records = self._infer_frame(
            frame,
            source_filename or p.name,
            frame_index,
            ts,
            imgsz,
            conf,
            iou,
            data_origin,
            "img",
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        fps = 1000.0 / max(1e-3, elapsed_ms)

        out_dir = Path(output_dir) if output_dir else config.ANNOTATED_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"annotated_{p.stem}.jpg"
        cv2.imwrite(str(out_path), _draw_detections(frame, records))

        counts = {"person": 0, "vehicle": 0, "building": 0}
        for r in records:
            counts[r.class_name] = counts.get(r.class_name, 0) + 1

        return (
            VisionSummary(
                total_frames_processed=1,
                inference_fps=round(fps, 2),
                avg_latency_ms=round(elapsed_ms, 2),
                backend=self.backend_name,
                model_name=Path(self.model_path_str).name,
                can_detect_aerial_buildings=self.can_detect_aerial_buildings,
                capability_notice=self.capability_notice,
                counts_by_class=counts,
                annotated_media_path=str(out_path),
                detections=records,
                data_origin=data_origin,
            ),
            out_path,
        )

    def detect_video(
        self,
        video_path: str | Path,
        imgsz: int = config.DEFAULT_IMGSZ,
        conf: float = config.DEFAULT_CONF_THRESHOLD,
        iou: float = config.DEFAULT_IOU_THRESHOLD,
        frame_stride: int = config.DEFAULT_FRAME_STRIDE,
        max_frames: int = 300,
        data_origin: DataOrigin = DataOrigin.REAL,
        output_dir: str | Path | None = None,
        max_duration_s: float = 120.0,
        max_resolution: int = 1280,
        max_inference_frames: int = 300,
        source_filename: str | None = None,
        progress_callback: Callable[[float], None] | None = None,
    ) -> tuple[VisionSummary, Optional[Path]]:
        p = Path(video_path)
        if not self.is_ready:
            return (
                VisionSummary(
                    model_name=self.model_path_str,
                    can_detect_aerial_buildings=self.can_detect_aerial_buildings,
                    capability_notice=self.capability_notice,
                    data_origin=data_origin,
                    warnings=[self.load_error or "Model not loaded"],
                ),
                None,
            )
        cap = cv2.VideoCapture(str(p))
        if not cap.isOpened():
            return (
                VisionSummary(
                    model_name=self.model_path_str,
                    can_detect_aerial_buildings=self.can_detect_aerial_buildings,
                    capability_notice=self.capability_notice,
                    data_origin=data_origin,
                    warnings=[f"Could not open video: {p.name}"],
                ),
                None,
            )

        fps_in = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if (
            not math.isfinite(fps_in)
            or fps_in <= 0
            or total_frames <= 0
            or max_duration_s <= 0
            or max_resolution <= 0
            or max_inference_frames <= 0
        ):
            cap.release()
            return (
                VisionSummary(
                    model_name=self.model_path_str,
                    can_detect_aerial_buildings=self.can_detect_aerial_buildings,
                    capability_notice=self.capability_notice,
                    data_origin=data_origin,
                    warnings=[f"Could not read valid duration or frame metadata for video '{p.name}'. "
                              "Try a supported MP4, MOV, or AVI file."],
                ),
                None,
            )

        source_frame_limit = max(1, min(total_frames, int(max_duration_s * fps_in)))
        sampled_frame_limit = max(1, min(max_frames, max_inference_frames))
        effective_stride = max(
            max(1, frame_stride),
            math.ceil(source_frame_limit / sampled_frame_limit),
        )
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 640)
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 480)
        scale = min(1.0, max_resolution / max(w, h))
        output_width = max(1, int(round(w * scale)))
        output_height = max(1, int(round(h * scale)))

        out_dir = Path(output_dir) if output_dir else config.ANNOTATED_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"annotated_{p.stem}.mp4"
        writer = cv2.VideoWriter(
            str(out_path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            max(1.0, fps_in / effective_stride),
            (output_width, output_height),
        )
        if not writer.isOpened():
            cap.release()
            writer.release()
            return (
                VisionSummary(
                    model_name=self.model_path_str,
                    can_detect_aerial_buildings=self.can_detect_aerial_buildings,
                    capability_notice=self.capability_notice,
                    data_origin=data_origin,
                    warnings=[f"Could not create an annotated video for '{p.name}'. "
                              "Check that the video codec is supported."],
                ),
                None,
            )

        all_records: list[DetectionRecord] = []
        processed = 0
        frame_idx = 0
        t_start = time.perf_counter()
        base_ts = datetime.now(timezone.utc).isoformat()
        progress_interval = max(1, source_frame_limit // 100)
        try:
            while frame_idx < source_frame_limit and processed < sampled_frame_limit:
                ok, frame = cap.read()
                if not ok:
                    break
                if frame_idx % effective_stride == 0:
                    if (
                        scale < 1.0
                        or frame.shape[1] != output_width
                        or frame.shape[0] != output_height
                    ):
                        frame = cv2.resize(frame, (output_width, output_height))
                    recs = self._infer_frame(
                        frame,
                        source_filename or p.name,
                        frame_idx,
                        base_ts,
                        imgsz,
                        conf,
                        iou,
                        data_origin,
                        "vid",
                    )
                    all_records.extend(recs)
                    writer.write(_draw_detections(frame, recs))
                    processed += 1
                frame_idx += 1
                if progress_callback and (
                    frame_idx % progress_interval == 0
                    or frame_idx >= source_frame_limit
                ):
                    progress_callback(min(frame_idx / source_frame_limit, 1.0))
        finally:
            cap.release()
            writer.release()
        if progress_callback:
            progress_callback(1.0)

        total_sec = max(1e-4, time.perf_counter() - t_start)
        inf_fps = processed / total_sec if processed else 0.0
        avg_ms = (total_sec * 1000.0 / processed) if processed else 0.0

        counts = {"person": 0, "vehicle": 0, "building": 0}
        for r in all_records:
            counts[r.class_name] = counts.get(r.class_name, 0) + 1

        warnings = []
        if total_frames / fps_in > max_duration_s:
            warnings.append(
                f"Video exceeds the {max_duration_s:g}-second limit; only the first "
                f"{max_duration_s:g} seconds were processed."
            )
        if effective_stride > max(1, frame_stride):
            warnings.append(
                f"Frame stride was increased to {effective_stride} to cap processing "
                f"at {sampled_frame_limit} sampled frames."
            )
        return (
            VisionSummary(
                total_frames_processed=processed,
                inference_fps=round(inf_fps, 2),
                avg_latency_ms=round(avg_ms, 2),
                backend=self.backend_name,
                model_name=Path(self.model_path_str).name,
                can_detect_aerial_buildings=self.can_detect_aerial_buildings,
                capability_notice=self.capability_notice,
                counts_by_class=counts,
                annotated_media_path=str(out_path),
                detections=all_records,
                data_origin=data_origin,
                warnings=warnings,
            ),
            out_path,
        )
