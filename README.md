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

## Dataset workspace
Place sourced media and original annotations under `data/`, and record each
source, licence, acquisition date, and local asset path in
[`data/dataset_sources.csv`](data/dataset_sources.csv). The folder layout and
validation command are documented in [`data/README.md`](data/README.md):

NMEA 0183 receiver logs (`.nmea`, `.log`, or `.txt`) are supported alongside
JSON, CSV, and DJI SRT telemetry. NMEA RMC/GGA/GNS/GSA/GSV/GST records retain
receiver fix quality, DOP, satellite counts, reported uncertainty, UTC epochs,
and only explicitly identified constellations (including NavIC talker/system
IDs). Supplied checksums are verified and retained with each matched epoch. A
generic `GN` sentence is not labelled NavIC. NMEA altitude is treated as
mean-sea-level altitude; pixel georeferencing needs an AGL altitude or a
supplied ground elevation, plus camera attitude and intrinsics.

Timed logs are matched to media in UTC within two seconds. Supply the media
capture start as ISO 8601 UTC to align video frames (using the video frame
rate) or images. Reported accuracy and ground-truth error are kept separate;
HDOP is not converted into metres without receiver-specific calibration.
Telemetry exports can include `gnss_constellations` and GNSS quality fields.
No receiver-specific binary/vendor decoder is enabled unless its format is
identified and supported by a supplied log. LLM agent prompts use an
India/Tamil Nadu pilot context and must not infer local services or conditions
absent from mission data.

```powershell
.\.venv\Scripts\python.exe scripts\validate_datasets.py
```
