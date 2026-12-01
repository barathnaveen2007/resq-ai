# RESQ AI — Agentic AI-Powered Disaster Assessment & Emergency Response

Built for **PromptWars × TechSpark** (aligned with ISRO Disaster Management Support Programme workflows).

## Key Capabilities
1. **Multimodal Ingestion & Validation** (`ingest/`): UAV images/videos, pre/post temporal imagery, EXIF, DJI-style `.srt`, JSON/CSV telemetry, GeoJSON infrastructure layers, and ground-truth checkpoints.
2. **Edge-Ready Computer Vision** (`vision/`): Ultralytics YOLO (`yolov8n.pt` or custom `AERIAL_MODEL_PATH`) + ONNX export & ONNX Runtime inference with FPS reporting. Explicitly discloses that COCO weights cannot detect aerial buildings and never fabricates them.
3. **Photogrammetric Georeferencing** (`geo/`): Pinhole ray -> attitude rotation -> ground-plane intersection -> ENU/WGS84 via `pyproj`. Missing metadata returns `coord_status="unavailable"` with `lat=None, lon=None`. Evaluates mean/median/RMSE/max error and `% <= 10 m` against ground truth.
4. **Damage & Flood Assessment** (`assessment/`): Deterministic RGB/HSV flood heuristic (`ESTIMATED`), two-timestamp change detection, and transparent weighted severity scoring (`Low`/`Moderate`/`High`/`Critical`) with an evidence table.
5. **Geospatial Intelligence** (`geo/spatial_analysis.py`): Nearest hospitals/shelters, population exposure, and road accessibility intersected against flood polygons (with clearly labelled `SAMPLE` fallback layers).
6. **6-Agent Pydantic Orchestrator** (`agents/`): Vision, Geolocation, Damage Assessment, Geospatial Intelligence, Emergency Response, and Report Generation agents using Groq LLM (`GROQ_API_KEY`) or deterministic `"Rule-based fallback (not an autonomous AI agent)"`.
7. **Command Center UI & Exports** (`ui/`, `exports/`): Hybrid Glassmorphism + Bento Box dark navy dashboard, Folium map, Plotly charts, human-in-the-loop approval controls (never auto-dispatches), and JSON/CSV/GeoJSON/Markdown/PDF exports.

## Quickstart
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m streamlit run app.py
```
