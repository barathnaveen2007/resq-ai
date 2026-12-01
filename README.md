# RESQ AI — Agentic AI-Powered Disaster Assessment & Emergency Response

Built for **PromptWars × TechSpark** (aligned with ISRO Disaster Management Support Programme workflows).

## Key Capabilities
1. **UAV analysis and satellite imagery support** (`ingest/`, `app.py`): Upload UAV/drone images and video or satellite imagery (JPEG/PNG/TIFF), with optional pre/post imagery, EXIF, DJI-style `.srt`, JSON/CSV telemetry, GeoJSON infrastructure layers, and ground-truth checkpoints.
2. **Object detection** (`vision/`): Ultralytics YOLO (`yolov8n.pt` or custom `AERIAL_MODEL_PATH`) and ONNX Runtime CPU run image/video inference; choose the backend in the sidebar. Custom aerial weights are needed for reliable building detection. Missing-model demo boxes are explicitly labelled simulated and are not presented as predictions. ONNX export and synthetic FPS benchmarking are available for edge deployment checks.
3. **Damage assessment** (`assessment/`): Image-based affected-area estimation, deterministic RGB/HSV flood heuristic (`ESTIMATED`), two-timestamp change detection, and transparent weighted severity scoring (`Low`/`Moderate`/`High`/`Critical`) with an evidence table.
4. **Geospatial intelligence** (`geo/`): Photogrammetric georeferencing, nearby hospitals/shelters, population exposure, road accessibility, and a Folium impact map. Missing metadata stays unavailable; fallback GIS layers are labelled `SAMPLE`.
5. **Agentic response planning** (`agents/`): Six Pydantic agents for vision, geolocation, damage assessment, geospatial intelligence, emergency response, and report generation, using Groq LLM (`GROQ_API_KEY`) or deterministic rule-based fallback. Recommendations require human approval; no automatic dispatch.
6. **Command Center UI & exports** (`ui/`, `exports/`): Image-analysis upload, annotated detection previews, structured JSON disaster assessment, impact visualization, Plotly charts, and JSON/CSV/GeoJSON/Markdown/PDF exports.

## Quickstart
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Render deployment

Render uses [`render.yaml`](render.yaml) to bind Streamlit to `0.0.0.0:$PORT`.
Set `APP_PASSWORD` and optionally `GROQ_API_KEY` in the Render environment.
Without `APP_PASSWORD` the password gate is disabled; without `GROQ_API_KEY`
the agents use the labelled rule-based fallback. Uploaded video processing is
limited to 120 seconds, 300 sampled frames, and 1280 pixels on the longest side.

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
