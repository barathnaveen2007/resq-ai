"""RESQ AI — End-to-End Streamlit Command Center Application."""

from __future__ import annotations

import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import streamlit as st

import config
from agents.orchestrator import AgentOrchestrator
from agents.schemas import DataOrigin, GroundTruthPoint, MissionReport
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
from ingest.metadata_parser import (
    parse_dji_srt,
    parse_exif_metadata,
    parse_metadata_csv,
    parse_metadata_json,
)
from ingest.validators import (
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
    meta_file: Any,
    geojson_file: Any,
    gt_file: Any,
    imgsz: int,
    conf: float,
    frame_stride: int,
    use_llm: bool,
) -> tuple[MissionReport | None, dict[str, Any]]:
    extra_media: dict[str, Any] = {}
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        p_path = tmp / primary_file.name
        p_path.write_bytes(primary_file.getvalue())

        is_video = p_path.suffix.lower() in {".mp4", ".mov", ".avi"}
        if is_video:
            ok, msg, _ = validate_video_file(p_path)
        else:
            ok, msg, _ = validate_image_file(p_path)
        if not ok:
            st.error(msg)
            return None, extra_media

        detector = DisasterDetector()
        if is_video:
            vision, _ = detector.detect_video(
                p_path, imgsz=imgsz, conf=conf, frame_stride=frame_stride, data_origin=DataOrigin.REAL
            )
        else:
            vision, _ = detector.detect_image(
                p_path, imgsz=imgsz, conf=conf, data_origin=DataOrigin.REAL
            )

        # Metadata
        metadata_list = []
        if meta_file is not None:
            raw_m = meta_file.getvalue()
            ext = Path(meta_file.name).suffix.lower()
            try:
                if ext == ".json":
                    metadata_list = parse_metadata_json(raw_m)
                elif ext == ".csv":
                    metadata_list = parse_metadata_csv(raw_m)
                elif ext == ".srt":
                    metadata_list = parse_dji_srt(raw_m.decode("utf-8", errors="replace"), p_path.name)
            except Exception as exc:
                st.warning(f"Metadata parse warning ({meta_file.name}): {exc}")
        elif not is_video:
            metadata_list = [parse_exif_metadata(p_path)]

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
            pre_path = tmp / pre_file.name
            pre_path.write_bytes(pre_file.getvalue())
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
            damage=damage,
            geospatial=geospatial,
            emergency_plan=plan,
        )
        return report, extra_media


def main() -> None:
    if "approval_state" not in st.session_state:
        st.session_state["approval_state"] = {}
    if "mission_report" not in st.session_state:
        st.session_state["mission_report"] = build_sample_mission_report()
    if "extra_media" not in st.session_state:
        st.session_state["extra_media"] = {}

    with st.sidebar:
        st.title("🛰 RESQ AI Controls")
        mode = st.radio("Data Source", ["Sample Disaster Scenario (SAMPLE)", "Upload Mission Data"])
        mission_name = st.text_input("Mission Name", value="Adyar Sector Assessment")
        imgsz = st.select_slider("Inference Size (px)", options=[320, 640], value=640)
        conf = st.slider("Confidence Threshold", 0.10, 0.90, 0.25, 0.05)
        frame_stride = st.slider("Video Frame Stride", 1, 30, 5, 1)
        use_llm = st.checkbox("Enable Groq LLM (if GROQ_API_KEY set)", value=True)

        if mode == "Sample Disaster Scenario (SAMPLE)":
            if st.button("Load / Reset Sample Scenario", use_container_width=True):
                st.session_state["mission_report"] = build_sample_mission_report()
                st.session_state["extra_media"] = {}
                st.rerun()
        else:
            primary_file = st.file_uploader("UAV Image / Video", type=["jpg", "jpeg", "png", "tif", "tiff", "mp4", "mov", "avi"])
            pre_file = st.file_uploader("Pre-Disaster Image (Optional)", type=["jpg", "jpeg", "png"])
            meta_file = st.file_uploader("Metadata (JSON / CSV / DJI SRT)", type=["json", "csv", "srt"])
            geojson_file = st.file_uploader("GIS Layers (GeoJSON)", type=["geojson", "json"])
            gt_file = st.file_uploader("Ground Truth (CSV / JSON)", type=["csv", "json"])
            if st.button("Run Disaster Assessment", type="primary", use_container_width=True):
                if primary_file is None:
                    st.error("Please upload a UAV image or video first.")
                else:
                    with st.spinner("Running Vision, Georef, Damage & Multi-Agent pipeline..."):
                        rep, extra = _run_pipeline_from_uploads(
                            mission_name, primary_file, pre_file, meta_file, geojson_file, gt_file,
                            imgsz, conf, frame_stride, use_llm,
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

    render_dashboard(
        report=st.session_state["mission_report"],
        approval_state=st.session_state["approval_state"],
        extra_media=st.session_state["extra_media"],
        export_panel_fn=_render_exports_panel,
    )


if __name__ == "__main__":
    main()
