# AI Usage Audit Log — RESQ AI (PromptWars × TechSpark)

> **Purpose**: Transparent audit log of how AI tools, models, and agentic pipelines were used in building and running RESQ AI.

## 1. Development Assistance
- **Agentic Coding Assistant**: Used for architecture planning, modular scaffolding across isolated parallel lanes, Pydantic schema design, unit/integration test authoring, and Streamlit Glassmorphism UI implementation.
- **Human / Engineering Verification**: All generated code is validated locally via `pytest`, end-to-end sample execution, and live dashboard verification. No unverified outputs, fabricated coordinates, or synthetic accuracy claims are permitted.

## 2. Runtime AI & ML Components in RESQ AI
| Component | Technology | Mode / Integrity Policy |
|---|---|---|
| Object Detection | Ultralytics YOLO (`yolov8n.pt` or custom `AERIAL_MODEL_PATH`) + ONNX Runtime | Detects `person` & `vehicle` on COCO weights; explicitly discloses inability to detect aerial buildings unless custom aerial weights are configured. |
| Flood Extent & Change | Deterministic RGB HSV water heuristic & pixel/structural delta | Explicitly labelled `ESTIMATED` with stated method and optical/canopy limitations. |
| Georeferencing | Photogrammetric ray-plane intersection + `pyproj` ENU/WGS84; timestamp-matched receiver telemetry | NMEA fix status/quality and source are retained per detection. Generic GNSS talker IDs are not labelled NavIC; HDOP is never treated as metres. NMEA MSL altitude requires a ground elevation to derive AGL. Missing/invalid fixes, unmatched timestamps, or missing camera pose/intrinsics produce `unavailable` coordinates. |
| Agentic Decision Support | 6 Pydantic-validated specialist agents (Vision, Geolocation, Damage, Geospatial, Response, Report) | Uses Groq API (`GROQ_API_KEY`) when configured, strictly grounded in computed evidence IDs; automatically falls back to deterministic `"Rule-based fallback (not an autonomous AI agent)"` when key is absent or calls fail. |

## 3. Data Provenance & Honesty Controls
- Every output carries a `DataOrigin` tag (`REAL`, `SAMPLE`, `SIMULATED`, `ESTIMATED`, `FALLBACK`).
- Sample GIS layers and demo assets trigger a persistent top banner in the UI.
- Emergency response plans always display `"Recommendation only, human decision required"` and never auto-dispatch.
