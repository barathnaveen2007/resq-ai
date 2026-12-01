"""RESQ AI — End-to-End Streamlit Command Center Application."""

from __future__ import annotations

import hmac
import os
import secrets
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
import statistics
from typing import Any

import streamlit as st
import cv2

import config
from agents.orchestrator import AgentOrchestrator
from agents.schemas import (
    DataOrigin,
    FrameMetadata,
    GnssSummary,
    GroundTruthPoint,
    MissionReport,
)
from assessment.change_detection import detect_temporal_change
from assessment.damage_scorer import assess_damage
from assessment.flood_heuristic import estimate_flood_extent
from exports.exporters import (
    export_detections_csv,
    export_geojson,
    export_json,
    export_markdown_report,
    export_pdf_report,
)
from geo.eval_accuracy import evaluate_georeferencing
from geo.georef import georeference_detections
from geo.spatial_analysis import analyze_geospatial
from ingest.metadata_parser import parse_exif_metadata
from ingest.telemetry import parse_telemetry_file, supported_telemetry_extensions
from ingest.nmea_parser import parse_nmea
from ingest.validators import (
    safe_upload_filename,
    validate_geojson_bytes,
    validate_ground_truth_bytes,
    validate_image_file,
    validate_video_file,
)
from sample_data.sample_scenario import build_sample_mission_report
from ui.panels import render_dashboard
from vision.detector import DisasterDetector
from vision.onnx_edge import benchmark_onnx_fps, export_to_onnx

st.set_page_config(page_title=config.APP_TITLE, page_icon="🛰", layout="wide")

MAX_VIDEO_DURATION_SECONDS = 120
MAX_VIDEO_RESOLUTION = 1280
MAX_VIDEO_INFERENCE_FRAMES = 300


@st.cache_resource(show_spinner="Loading detection model...")
def _get_detector(backend: str, model_path: str) -> DisasterDetector:
    return DisasterDetector(model_path=model_path, backend=backend)


def _password_matches(candidate: str, configured_password: str) -> bool:
    return not configured_password or hmac.compare_digest(candidate, configured_password)


def _password_gate() -> bool:
    configured_password = os.environ.get("APP_PASSWORD", "")
    if not configured_password:
        return True
    candidate = st.text_input("Application password", type="password", key="app_password")
    if not _password_matches(candidate, configured_password):
        st.info("Enter the application password to continue.")
        return False
    return True


def _write_upload(uploaded_file: Any, directory: Path) -> tuple[Path, str]:
    """Write an upload to a random temporary filename and preserve its safe source name."""
    source_name = safe_upload_filename(uploaded_file.name)
    path = directory / f"{secrets.token_hex(16)}{Path(source_name).suffix.lower()}"
    path.write_bytes(uploaded_file.getvalue())
    return path, source_name


def _summarize_gnss(records: list[FrameMetadata]) -> GnssSummary | None:
    gnss_records = [
        record
        for record in records
        if record.positioning_source != "unknown"
        or record.gnss_fix_valid is not None
        or record.gnss_constellations
        or record.gnss_hdop is not None
        or record.gnss_altitude_m is not None
        or (record.lat is not None and record.lon is not None)
    ]
    if not gnss_records:
        return None
    sources = sorted(
        {
            record.positioning_source
            for record in gnss_records
            if record.positioning_source != "unknown"
        }
    )
    timestamps = sorted(record.timestamp for record in gnss_records if record.timestamp)
    hdop_values = [
        record.gnss_hdop
        for record in gnss_records
        if record.gnss_hdop is not None
    ]
    accuracy_values = [
        record.gnss_horizontal_accuracy_m
        for record in gnss_records
        if record.gnss_horizontal_accuracy_m is not None
    ]
    sigma_values = [
        record.gnss_horizontal_sigma_m
        for record in gnss_records
        if record.gnss_horizontal_sigma_m is not None
    ]
    satellites_used = [
        record.gnss_satellites_used
        for record in gnss_records
        if record.gnss_satellites_used is not None
    ]
    satellites_in_view = [
        record.gnss_satellites_in_view
        for record in gnss_records
        if record.gnss_satellites_in_view is not None
    ]
    receiver_models = sorted(
        {record.receiver_model for record in gnss_records if record.receiver_model}
    )
    checksum_statuses = {
        record.nmea_checksum_status
        for record in gnss_records
        if record.nmea_checksum_status != "not_applicable"
    }
    altitude_records = [
        record for record in gnss_records if record.gnss_altitude_m is not None
    ]
    latest_altitude = max(
        altitude_records,
        key=lambda record: record.timestamp or "",
        default=None,
    )
    return GnssSummary(
        positioning_source=" + ".join(sources) if sources else "unknown",
        receiver_model=receiver_models[0] if len(receiver_models) == 1 else None,
        record_count=len(gnss_records),
        valid_fix_count=sum(record.gnss_fix_valid is True for record in gnss_records),
        constellations=sorted(
            {name for record in gnss_records for name in record.gnss_constellations}
        ),
        first_timestamp=timestamps[0] if timestamps else None,
        last_timestamp=timestamps[-1] if timestamps else None,
        max_satellites_used=max(satellites_used, default=None),
        max_satellites_in_view=max(satellites_in_view, default=None),
        median_hdop=statistics.median(hdop_values) if hdop_values else None,
        minimum_reported_horizontal_accuracy_m=min(accuracy_values, default=None),
        minimum_reported_horizontal_sigma_m=min(sigma_values, default=None),
        last_reported_altitude_m=(
            latest_altitude.gnss_altitude_m if latest_altitude else None
        ),
        altitude_reference=(
            latest_altitude.altitude_reference if latest_altitude else "unknown"
        ),
        warnings=sorted(
            {warning for record in gnss_records for warning in record.warnings}
        ),
        nmea_checksum_status=(
            "contains_invalid"
            if "contains_invalid" in checksum_statuses
            else "mixed"
            if "mixed" in checksum_statuses
            or {"verified", "not_present"}.issubset(checksum_statuses)
            else "verified"
            if "verified" in checksum_statuses
            else "not_present"
            if "not_present" in checksum_statuses
            else "not_applicable"
        ),
    )


def _render_exports_panel(report: MissionReport, approval_state: dict[str, str]) -> None:
    st.subheader("Download Mission Outputs")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.download_button(
        "JSON",
        data=export_json(report),
        file_name=f"{report.mission_id}.json",
        mime="application/json",
    )
    c2.download_button(
        "CSV",
        data=export_detections_csv(report),
        file_name=f"{report.mission_id}_detections.csv",
        mime="text/csv",
    )
    c3.download_button(
        "GeoJSON",
        data=export_geojson(report),
        file_name=f"{report.mission_id}.geojson",
        mime="application/geo+json",
    )
    c4.download_button(
        "Markdown",
        data=export_markdown_report(report, approval_state),
        file_name=f"{report.mission_id}_report.md",
        mime="text/markdown",
    )
    c5.download_button(
        "PDF",
        data=export_pdf_report(report, approval_state),
        file_name=f"{report.mission_id}_report.pdf",
        mime="application/pdf",
    )


def _run_pipeline_from_uploads(
    mission_name: str,
    primary_file: Any,
    pre_file: Any,
    meta_files: list[Any] | None,
    geojson_file: Any,
    gt_file: Any,
    imgsz: int,
    conf: float,
    frame_stride: int,
    use_llm: bool,
    vision_backend: str = "ultralytics",
    capture_start_utc: str = "",
) -> tuple[MissionReport | None, dict[str, Any]]:
    extra_media: dict[str, Any] = {}
    capture_start: datetime | None = None
    if capture_start_utc.strip():
        try:
            parsed_capture_time = datetime.fromisoformat(
                capture_start_utc.strip().replace("Z", "+00:00")
            )
        except ValueError:
            st.error("Capture time must be ISO 8601 UTC, for example 2026-12-01T06:00:00Z.")
            return None, extra_media
        if parsed_capture_time.tzinfo is None or parsed_capture_time.utcoffset() != timedelta(0):
            st.error("Capture time must include a UTC timezone (Z or +00:00).")
            return None, extra_media
        capture_start = parsed_capture_time.astimezone(timezone.utc)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        primary_dir = tmp / "primary"
        primary_dir.mkdir()
        p_path, source_name = _write_upload(primary_file, primary_dir)

        is_video = p_path.suffix.lower() in {".mp4", ".mov", ".avi"}
        video_info = None
        if is_video:
            ok, msg, video_info = validate_video_file(p_path)
        else:
            ok, msg, _ = validate_image_file(p_path)
        if not ok:
            st.error(msg)
            return None, extra_media

        model_path = (
            config.ONNX_MODEL_PATH
            if vision_backend == "onnx"
            else config.AERIAL_MODEL_PATH or config.YOLO_MODEL_PATH
        )
        detector = _get_detector(vision_backend, model_path)
        if not detector.is_ready:
            st.error(
                "The detection model could not be loaded. No model detections will be "
                f"generated. {detector.load_error or 'Check the configured model path.'}"
            )
        if is_video:
            progress = st.progress(0.0, text="Preparing video processing...")
            try:
                vision, _ = detector.detect_video(
                    p_path,
                    imgsz=imgsz,
                    conf=conf,
                    frame_stride=frame_stride,
                    data_origin=DataOrigin.REAL,
                    max_duration_s=MAX_VIDEO_DURATION_SECONDS,
                    max_resolution=MAX_VIDEO_RESOLUTION,
                    max_inference_frames=MAX_VIDEO_INFERENCE_FRAMES,
                    source_filename=source_name,
                    progress_callback=lambda value: progress.progress(
                        value, text=f"Processing video ({value:.0%})..."
                    ),
                )
            except (cv2.error, OSError, RuntimeError, ValueError) as exc:
                st.error(
                    f"Video processing failed ({type(exc).__name__}). "
                    "Check that the file is a supported, readable MP4, MOV, or AVI."
                )
                return None, extra_media
            finally:
                progress.empty()
        else:
            try:
                vision, _ = detector.detect_image(
                    p_path,
                    imgsz=imgsz,
                    conf=conf,
                    data_origin=DataOrigin.REAL,
                    source_filename=source_name,
                )
            except (cv2.error, OSError, RuntimeError, ValueError) as exc:
                st.error(
                    f"Image processing failed ({type(exc).__name__}). "
                    "Check that the image is supported and readable."
                )
                return None, extra_media

        if capture_start is not None:
            if is_video:
                fps = float((video_info or {}).get("fps") or 0.0)
                if fps <= 0.0:
                    st.error("Cannot align video frames: the video does not report a valid frame rate.")
                    return None, extra_media
                vision = vision.model_copy(
                    update={
                        "detections": [
                            detection.model_copy(
                                update={
                                    "timestamp": (
                                        capture_start
                                        + timedelta(seconds=detection.frame_index / fps)
                                    ).isoformat(),
                                    "timestamp_source": "capture_time",
                                }
                            )
                            for detection in vision.detections
                        ]
                    }
                )
            else:
                vision = vision.model_copy(
                    update={
                        "detections": [
                            detection.model_copy(
                                update={
                                    "timestamp": capture_start.isoformat(),
                                    "timestamp_source": "capture_time",
                                }
                            )
                            for detection in vision.detections
                        ]
                    }
                )

        # Metadata
        metadata_list = []
        for meta_file in meta_files or []:
            raw_m = meta_file.getvalue()
            try:
                metadata_list.extend(
                    parse_telemetry_file(
                        meta_file.name,
                        raw_m,
                        source_name,
                        reference_date=capture_start.date() if capture_start else None,
                    )
                )
            except Exception as exc:
                st.warning(f"Metadata parse warning ({meta_file.name}): {exc}")
        if not metadata_list and not meta_files and not is_video:
            metadata_list = [parse_exif_metadata(p_path)]
        metadata_list = [
            metadata.model_copy(update={"source_file": source_name})
            for metadata in metadata_list
        ]
        for warning in vision.warnings:
            st.warning(warning)

        georef_dets = georeference_detections(vision.detections, metadata_list)
        vision = vision.model_copy(update={"detections": georef_dets})

        # Ground truth
        gt_points: list[GroundTruthPoint] = []
        if gt_file is not None:
            gt_ok, gt_msg, gt_rows = validate_ground_truth_bytes(gt_file.getvalue(), gt_file.name)
            if gt_ok and gt_rows:
                gt_points = [GroundTruthPoint(**r) for r in gt_rows]
            else:
                st.warning(gt_msg)

        georef_eval, verified_dets = evaluate_georeferencing(
            vision.detections, gt_points, target_error_m=config.GEOREF_TARGET_ERROR_M, data_origin=DataOrigin.REAL
        )
        vision = vision.model_copy(update={"detections": verified_dets})
        # Flood & Change detection
        pose, _ = metadata_list[0].to_pose_if_complete() if metadata_list else (None, [])
        intr = metadata_list[0].intrinsics if metadata_list else None
        flood_eval, flood_mask = (None, None)
        if not is_video:
            flood_eval, flood_mask = estimate_flood_extent(p_path, uav_pose=pose, intrinsics=intr)

        change_res = None
        if pre_file is not None and not is_video:
            pre_dir = tmp / "pre"
            pre_dir.mkdir()
            pre_path, _ = _write_upload(pre_file, pre_dir)
            pre_ok, pre_msg, _ = validate_image_file(pre_path)
            if pre_ok:
                change_res = detect_temporal_change(pre_path, p_path)
                extra_media["diff_image_path"] = change_res.diff_image_path
            else:
                st.warning(pre_msg)
        else:
            change_res = detect_temporal_change(None, p_path if not is_video else None)

        damage = assess_damage(
            vision.detections,
            flood_assessment=flood_eval,
            change_detection=change_res,
            flood_mask=flood_mask,
        )

        # Geospatial
        gj_data = None
        using_sample_gis = True
        if geojson_file is not None:
            gj_ok, gj_msg, parsed_gj = validate_geojson_bytes(geojson_file.getvalue(), geojson_file.name)
            if gj_ok and parsed_gj is not None:
                gj_data = parsed_gj
                using_sample_gis = False
            else:
                st.warning(f"{gj_msg} Falling back to SAMPLE GIS layers.")

        geospatial = analyze_geospatial(
            gj_data,
            vision.detections,
            flood_polygons_geojson=flood_eval.flood_polygons_geojson if flood_eval else None,
            using_sample=using_sample_gis,
        )

        plan = AgentOrchestrator(use_llm=use_llm).run(vision, georef_eval, damage, geospatial)

        report = MissionReport(
            mission_id=f"RESQ-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}",
            mission_name=mission_name or p_path.name,
            generated_at=datetime.now(timezone.utc).isoformat(),
            data_origin=DataOrigin.REAL,
            using_sample_data=using_sample_gis,
            vision=vision,
            georef_eval=georef_eval,
            gnss_summary=_summarize_gnss(metadata_list),
            damage=damage,
            geospatial=geospatial,
            emergency_plan=plan,
        )
        return report, extra_media


def main() -> None:
    if not _password_gate():
        st.stop()

    if "approval_state" not in st.session_state:
        st.session_state["approval_state"] = {}
    if "mission_report" not in st.session_state:
        st.session_state["mission_report"] = None
    if "extra_media" not in st.session_state:
        st.session_state["extra_media"] = {}

    with st.sidebar:
        st.title("🛰 RESQ AI Controls")
        mode = st.radio("Data Source", ["Upload Mission Data", "Sample Disaster Scenario (SAMPLE)"])
        mission_name = st.text_input("Mission Name", value="Adyar Sector Assessment")
        imgsz = st.select_slider("Inference Size (px)", options=[320, 640], value=640)
        conf = st.slider("Confidence Threshold", 0.10, 0.90, 0.25, 0.05)
        frame_stride = st.slider("Video Frame Stride", 1, 30, 5, 1)
        vision_backend = st.selectbox(
            "Inference Backend",
            ["Ultralytics", "ONNX Runtime (CPU)"],
            help=(
                "ONNX mode runs uploaded media on CPU using ONNX_MODEL_PATH and its exported input size. "
                "The inference-size slider applies to Ultralytics."
            ),
        )
        backend_key = "onnx" if vision_backend == "ONNX Runtime (CPU)" else "ultralytics"
        use_llm = st.checkbox("Enable Groq LLM (if GROQ_API_KEY set)", value=True)
        background_effects = st.checkbox("Background effects", value=False)

        if mode == "Sample Disaster Scenario (SAMPLE)":
            if st.button("Load / Reset Sample Scenario", use_container_width=True):
                st.session_state["mission_report"] = build_sample_mission_report()
                st.session_state["extra_media"] = {}
                st.rerun()
        else:
            st.subheader("Satellite / Drone Image Analysis")
            st.caption("Upload satellite imagery or a UAV/drone image or video for assessment.")
            primary_file = st.file_uploader("Upload Satellite / Drone Image or Video", type=["jpg", "jpeg", "png", "tif", "tiff", "mp4", "mov", "avi"])
            pre_file = st.file_uploader("Pre-Disaster Image (Optional)", type=["jpg", "jpeg", "png"])
            meta_files = st.file_uploader(
                "Telemetry / Metadata (NMEA, JSON, CSV, or DJI SRT)",
                type=[
                    extension.lstrip(".")
                    for extension in supported_telemetry_extensions()
                ],
                accept_multiple_files=True,
            )
            capture_start_utc = st.text_input(
                "Media capture start (UTC, optional)",
                placeholder="2026-12-01T06:00:00Z",
                help="Required to align an image/video timestamp with dated receiver logs. "
                "Video frames are offset using the video frame rate.",
            )
            geojson_file = st.file_uploader("GIS Layers (GeoJSON)", type=["geojson", "json"])
            gt_file = st.file_uploader("Ground Truth (CSV / JSON)", type=["csv", "json"])
            if st.button("Run Disaster Assessment", type="primary", use_container_width=True):
                if primary_file is None:
                    st.error("Please upload a UAV image or video first.")
                else:
                    with st.spinner("Running Vision, Georef, Damage & Multi-Agent pipeline..."):
                        rep, extra = _run_pipeline_from_uploads(
                            mission_name=mission_name,
                            primary_file=primary_file,
                            pre_file=pre_file,
                            meta_files=meta_files,
                            geojson_file=geojson_file,
                            gt_file=gt_file,
                            imgsz=imgsz,
                            conf=conf,
                            frame_stride=frame_stride,
                            use_llm=use_llm,
                            vision_backend=backend_key,
                            capture_start_utc=capture_start_utc,
                        )
                        if rep is not None:
                            st.session_state["mission_report"] = rep
                            st.session_state["extra_media"] = extra
                            st.rerun()

        st.divider()
        if st.button("Export ONNX & Benchmark Edge FPS", use_container_width=True):
            with st.spinner("Exporting ONNX & benchmarking..."):
                onnx_p, msg = export_to_onnx(imgsz=imgsz)
                if onnx_p:
                    bench = benchmark_onnx_fps(onnx_p, imgsz=imgsz, runs=3)
                    st.success(f"{msg} | Edge CPU: {bench.get('fps', 0)} FPS ({bench.get('note', '')})")
                else:
                    st.warning(msg)

    if st.session_state["mission_report"] is None:
        from ui.theme import inject_theme
        from ui.components import tile, state_card
        inject_theme(background_effects=background_effects)
        st.markdown(
            tile(
                "RESQ AI — Ready for Real Mission Data",
                "Upload UAV imagery/video, telemetry (EXIF/SRT/JSON/CSV), GeoJSON layers, and optional Ground Truth in the sidebar.",
                origin_badge="REAL",
                elevation=2,
            ),
            unsafe_allow_html=True,
        )
        st.markdown(
            state_card(
                "empty",
                "No Mission Loaded",
                "Upload a UAV image or video in the sidebar and click 'Run Disaster Assessment' to process real data.",
            ),
            unsafe_allow_html=True,
        )
    else:
        render_dashboard(
            report=st.session_state["mission_report"],
            approval_state=st.session_state["approval_state"],
            extra_media=st.session_state["extra_media"],
            export_panel_fn=_render_exports_panel,
            background_effects=background_effects,
        )


if __name__ == "__main__":
    main()
