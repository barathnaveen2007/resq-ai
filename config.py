"""Central configuration for RESQ AI."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

OUTPUTS_DIR = BASE_DIR / "outputs"
ANNOTATED_DIR = OUTPUTS_DIR / "annotated"
EXPORTS_DIR = OUTPUTS_DIR / "exports"
MODELS_DIR = OUTPUTS_DIR / "models"
SAMPLE_DATA_DIR = BASE_DIR / "sample_data"

for _d in (OUTPUTS_DIR, ANNOTATED_DIR, EXPORTS_DIR, MODELS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

# Secrets — read strictly from environment variables, never hardcoded
GROQ_API_KEY: str = os.environ.get("GROQ_API_KEY", "").strip()
GROQ_MODEL: str = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile").strip()

# Vision settings
YOLO_MODEL_PATH: str = os.environ.get("YOLO_MODEL_PATH", "yolov8n.pt").strip()
AERIAL_MODEL_PATH: str = os.environ.get("AERIAL_MODEL_PATH", "").strip()
ONNX_MODEL_PATH: str = os.environ.get(
    "ONNX_MODEL_PATH", str(MODELS_DIR / "resq_detector.onnx")
).strip()

DEFAULT_IMGSZ: int = 640
DEFAULT_CONF_THRESHOLD: float = 0.25
DEFAULT_IOU_THRESHOLD: float = 0.45
DEFAULT_FRAME_STRIDE: int = 5

# Georeferencing target
GEOREF_TARGET_ERROR_M: float = float(os.environ.get("GEOREF_TARGET_ERROR_M", "10.0"))

# Severity scoring weights (sum to 1.0)
SEVERITY_WEIGHTS: dict[str, float] = {
    "flood_coverage": 0.30,
    "people_in_hazard": 0.30,
    "vehicles_in_hazard": 0.15,
    "buildings_affected": 0.15,
    "temporal_change": 0.10,
}

APP_TITLE = "RESQ AI — Disaster Assessment & Emergency Response"
APP_SUBTITLE = "Agentic AI × Geospatial & Edge Vision Command Center"
