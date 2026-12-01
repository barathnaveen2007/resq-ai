"""ONNX export and ONNX Runtime edge inference utilities."""

from __future__ import annotations

import ast
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import onnxruntime as ort

import config


def resolve_yolo_weights(model_path: str | None = None) -> Path:
    """Resolve YOLO weights path, falling back to workspace yolov8n.pt."""
    raw = (model_path or config.YOLO_MODEL_PATH).strip()
    p = Path(raw)
    if p.exists():
        return p
    alt = config.BASE_DIR / raw
    if alt.exists():
        return alt
    return p


def export_to_onnx(
    model_path: str | None = None,
    output_path: str | Path | None = None,
    imgsz: int = config.DEFAULT_IMGSZ,
) -> tuple[Path | None, str]:
    """Export a YOLO .pt model to ONNX format for edge deployment."""
    try:
        from ultralytics import YOLO

        weights = resolve_yolo_weights(model_path)
        if not weights.exists():
            return None, f"Model weights not found at {weights}"
        model = YOLO(str(weights))
        exported = Path(model.export(format="onnx", imgsz=imgsz, simplify=False))
        target = Path(output_path) if output_path else Path(config.ONNX_MODEL_PATH)
        target.parent.mkdir(parents=True, exist_ok=True)
        if exported.resolve() != target.resolve():
            target.write_bytes(exported.read_bytes())
        return target, f"Exported ONNX model to {target.name}"
    except Exception as exc:
        return None, f"ONNX export failed: {exc}"


def benchmark_onnx_fps(
    onnx_path: str | Path, imgsz: int = config.DEFAULT_IMGSZ, runs: int = 5
) -> dict[str, Any]:
    """Run synthetic tensor benchmark on ONNX Runtime to measure edge latency/FPS."""
    p = Path(onnx_path)
    if not p.exists():
        return {"ok": False, "error": f"ONNX file not found: {p}", "fps": 0.0}
    try:
        sess = ort.InferenceSession(str(p), providers=["CPUExecutionProvider"])
        inp_name = sess.get_inputs()[0].name
        dummy = np.zeros((1, 3, imgsz, imgsz), dtype=np.float32)
        sess.run(None, {inp_name: dummy})  # warmup
        t0 = time.perf_counter()
        for _ in range(max(1, runs)):
            sess.run(None, {inp_name: dummy})
        elapsed = max(1e-6, time.perf_counter() - t0)
        fps = runs / elapsed
        return {
            "ok": True,
            "fps": round(fps, 2),
            "avg_latency_ms": round((elapsed / runs) * 1000.0, 2),
            "provider": sess.get_providers()[0],
            "note": "Synthetic tensor benchmark (dummy input)",
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc), "fps": 0.0}


def load_onnx_session(onnx_path: str | Path) -> tuple[ort.InferenceSession, dict[int, str]]:
    """Load a CPU ONNX session and its exported class-name metadata."""
    path = Path(onnx_path)
    if not path.exists():
        raise FileNotFoundError(f"ONNX model not found: {path}")
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    names = _read_class_names(session)
    if not names:
        raise ValueError(f"ONNX model does not include class-name metadata: {path.name}")
    return session, names


def _read_class_names(session: ort.InferenceSession) -> dict[int, str]:
    raw_names = session.get_modelmeta().custom_metadata_map.get("names")
    if not raw_names:
        return {}
    try:
        parsed_names = ast.literal_eval(raw_names)
        return {int(class_id): str(name) for class_id, name in parsed_names.items()}
    except (ValueError, SyntaxError, AttributeError) as exc:
        raise ValueError("Invalid ONNX class-name metadata.") from exc


def infer_onnx_image(
    onnx_path: str | Path,
    image_bgr: np.ndarray,
    conf: float = config.DEFAULT_CONF_THRESHOLD,
    iou: float = config.DEFAULT_IOU_THRESHOLD,
    imgsz: int = config.DEFAULT_IMGSZ,
    session: ort.InferenceSession | None = None,
) -> list[dict[str, Any]]:
    """Run ONNX Runtime object detection on a BGR image with NMS."""
    p = Path(onnx_path)
    if not p.exists() or image_bgr is None or image_bgr.size == 0:
        return []
    h, w = image_bgr.shape[:2]
    sess = session or ort.InferenceSession(str(p), providers=["CPUExecutionProvider"])
    input_shape = sess.get_inputs()[0].shape
    input_h = input_shape[-2] if isinstance(input_shape[-2], int) else imgsz
    input_w = input_shape[-1] if isinstance(input_shape[-1], int) else imgsz
    resized = cv2.resize(image_bgr, (input_w, input_h))
    rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    tensor = np.transpose(rgb, (2, 0, 1))[None, ...]

    inp_name = sess.get_inputs()[0].name
    outputs = sess.run(None, {inp_name: tensor})[0]
    preds = np.squeeze(outputs, axis=0)
    if preds.ndim != 2:
        raise ValueError(f"Unsupported ONNX detector output shape: {outputs.shape}")
    names = _read_class_names(sess)
    feature_count = 4 + len(names) if names else None
    if feature_count is not None:
        if preds.shape[0] == feature_count:
            preds = preds.T
        elif preds.shape[1] != feature_count:
            raise ValueError(f"Unsupported ONNX detector output shape: {outputs.shape}")
    elif preds.shape[0] < preds.shape[1]:
        preds = preds.T
    if preds.shape[0] == 0 or preds.shape[1] <= 4:
        raise ValueError(f"Unsupported ONNX detector output shape: {outputs.shape}")

    boxes_xywh = preds[:, :4]
    class_scores = preds[:, 4:]
    cls_ids = np.argmax(class_scores, axis=1)
    confs = class_scores[np.arange(len(preds)), cls_ids]

    keep = confs >= conf
    if not np.any(keep):
        return []

    boxes_xywh = boxes_xywh[keep]
    confs = confs[keep]
    cls_ids = cls_ids[keep]

    sx, sy = w / float(input_w), h / float(input_h)
    xyxy_boxes = []
    cv_boxes = []
    for (cx, cy, bw, bh) in boxes_xywh:
        x1 = max(0.0, (cx - bw / 2.0) * sx)
        y1 = max(0.0, (cy - bh / 2.0) * sy)
        x2 = min(float(w), (cx + bw / 2.0) * sx)
        y2 = min(float(h), (cy + bh / 2.0) * sy)
        xyxy_boxes.append([x1, y1, x2, y2])
        cv_boxes.append([int(x1), int(y1), int(max(1, x2 - x1)), int(max(1, y2 - y1))])

    indices = cv2.dnn.NMSBoxes(cv_boxes, confs.tolist(), conf, iou)
    results: list[dict[str, Any]] = []
    if len(indices) > 0:
        for idx in np.array(indices).flatten():
            results.append(
                {
                    "class_id": int(cls_ids[idx]),
                    "confidence": float(confs[idx]),
                    "bbox_xyxy": [round(v, 2) for v in xyxy_boxes[idx]],
                }
            )
    return results
