# RESQ AI — Judge Q&A

- **Q: Why does COCO `yolov8n.pt` report 0 buildings?**
  - *A*: Standard COCO-80 does not include an aerial rooftop/building class. Rather than faking detections, `DisasterDetector` sets `can_detect_aerial_buildings=False` and supports custom aerial weights via `AERIAL_MODEL_PATH`.
- **Q: How do you handle missing drone GNSS or gimbal metadata?**
  - *A*: `geo/georef.py` never invents coordinates. It sets `coord_status="unavailable"`, `lat=None`, `lon=None`, records the exact missing fields in `coord_reason`, and excludes the point from map markers while keeping it in the detection table and CSV.
- **Q: How does your system achieve <= 10 m georeferencing error?**
  - *A*: No fixed real-world accuracy is claimed. The pinhole camera and `pyproj` produce a geometric estimate; positional error is measured only against supplied ground-truth checkpoints. HDOP remains dimensionless and is not converted into metres without receiver-specific calibration.
- **Q: What happens if `GROQ_API_KEY` is missing or the API fails?**
  - *A*: Every agent automatically falls back to deterministic `"Rule-based fallback (not an autonomous AI agent)"` and logs the mode and any error in the Agent Trace Log.
