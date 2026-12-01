"""Dashboard panels composing the RESQ AI Bento Grid."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Callable, Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from agents.schemas import CoordStatus, DataOrigin, MissionReport
from sample_data.sample_scenario import build_sample_mission_report
from ui.components import animated_visual_modes, badge, kpi, sample_data_banner, severity_pill, state_card, tile
from ui.map_view import render_map_hero
from ui.theme import inject_theme


def render_top_bar(report: MissionReport) -> None:
    radar_svg = (
        '<svg class="resq-radar-icon" aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" '
        'style="vertical-align:middle;margin-right:8px;">'
        '<circle cx="12" cy="12" r="10" fill="none" stroke="#3DA5FF" stroke-width="1.5" stroke-opacity="0.45"/>'
        '<circle cx="12" cy="12" r="5" fill="none" stroke="#3DA5FF" stroke-width="1" stroke-opacity="0.35"/>'
        '<line x1="12" y1="12" x2="12" y2="2" stroke="#2ED47A" stroke-width="2" stroke-linecap="round">'
        '<animateTransform attributeName="transform" type="rotate" from="0 12 12" to="360 12 12" dur="2.5s" repeatCount="indefinite"/>'
        '</line>'
        '<circle cx="12" cy="12" r="2.2" fill="#2ED47A"/>'
        '</svg>'
    )
    st.markdown(
        f'<div class="resq-tile elev-2" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">'
        f'<div><h1 style="font-size:1.25rem;font-weight:700;margin:0;">'
        f'{radar_svg}RESQ AI — {html.escape(report.mission_name)}</h1>'
        f'<div class="resq-tile-sub mono">Mission {html.escape(report.mission_id)} | {html.escape(report.generated_at)}</div></div>'
        f'<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">'
        f'{badge(report.data_origin.value.upper(), report.data_origin.value)}'
        f'{badge(report.emergency_plan.ai_mode_summary, "fallback" if "fallback" in report.emergency_plan.ai_mode_summary.lower() else "real")}'
        f'</div></div>',
        unsafe_allow_html=True,
    )


def render_kpi_row(report: MissionReport) -> None:
    c1, c2, c3, c4 = st.columns(4)
    dmg = report.damage
    cnt = report.vision.counts_by_class
    with c1:
        st.markdown(
            kpi("Severity", f"{dmg.severity_level.value} ({dmg.severity_score:.0f})", dmg.summary[:48], "#FF3B3B", "▲", dmg.data_origin.value.upper()),
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            kpi("People Detected", str(cnt.get("person", 0)), f"{dmg.people_in_hazard_count} in hazard zone", "#3DA5FF", "👤", report.vision.data_origin.value.upper()),
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            kpi("Vehicles Detected", str(cnt.get("vehicle", 0)), f"{dmg.vehicles_in_hazard_count} in hazard zone", "#FF7A1A", "🚗", report.vision.data_origin.value.upper()),
            unsafe_allow_html=True,
        )
    with c4:
        buildings_supported = (
            report.vision.can_detect_aerial_buildings
            or report.vision.data_origin == DataOrigin.SAMPLE
        )
        building_value = (
            str(cnt.get("building", 0))
            if buildings_supported
            else "Not supported"
        )
        b_note = (
            "Aerial weights active"
            if report.vision.can_detect_aerial_buildings
            else "Sample scenario data"
            if report.vision.data_origin == DataOrigin.SAMPLE
            else "Not supported by this model - aerial weights required"
        )
        st.markdown(
            kpi("Buildings", building_value, b_note, "#2ED47A", "🏢", report.vision.data_origin.value.upper()),
            unsafe_allow_html=True,
        )


def render_priority_and_recommendations(
    report: MissionReport, approval_state: dict[str, str]
) -> None:
    st.markdown(
        tile(
            "Agentic Disaster Assessment",
            "Recommendation only, human decision required — no auto-dispatch",
            origin_badge=report.emergency_plan.data_origin.value.upper(),
        ),
        unsafe_allow_html=True,
    )
    recs = report.emergency_plan.recommendations
    if not recs:
        st.markdown(state_card("empty", "No Recommendations", "Run assessment to generate recommendations."), unsafe_allow_html=True)
        return

    for rec in recs:
        dec = approval_state.get(rec.id, rec.human_approval)
        with st.container():
            st.markdown(
                f"{severity_pill(rec.priority)} &nbsp; **{rec.title}** (`{rec.id}`)",
                unsafe_allow_html=True,
            )
            st.caption(f"Reason: {rec.reason} | Action: {rec.suggested_action}")
            st.caption(f"Evidence: {', '.join(rec.supporting_evidence)} | Limits: {rec.limitations}")
            b1, b2, b3 = st.columns([1, 1, 2])
            if b1.button(
                "Approve",
                key=f"app_{rec.id}",
                help=f"Approve recommendation: {rec.title}",
            ):
                approval_state[rec.id] = "approved"
                st.rerun()
            if b2.button(
                "Reject",
                key=f"rej_{rec.id}",
                help=f"Reject recommendation: {rec.title}",
            ):
                approval_state[rec.id] = "rejected"
                st.rerun()
            b3.markdown(f"**Decision:** `{approval_state.get(rec.id, dec).upper()}`")
            st.divider()


def render_assessment_report(report: MissionReport) -> None:
    counts = report.vision.counts_by_class
    flood = report.damage.flood_assessment
    simulated_count = sum(
        detection.data_origin.value == "simulated"
        for detection in report.vision.detections
    )
    real_count = len(report.vision.detections) - simulated_count
    affected_pct = flood.flooded_area_pct if flood is not None else None
    if affected_pct is None:
            affected_area = "Unknown"
    elif affected_pct >= 25:
            affected_area = "High"
    elif affected_pct >= 10:
            affected_area = "Moderate"
    elif affected_pct > 0:
            affected_area = "Low"
    else:
            affected_area = "Not identified"

    priorities = {"Low": 0, "Moderate": 1, "High": 2, "Critical": 3}
    priority = max(
            (rec.priority.value for rec in report.emergency_plan.recommendations),
            key=lambda value: priorities[value],
            default=report.damage.severity_level.value,
    )
    assessment = {
            "people": counts.get("person", 0),
            "vehicles": counts.get("vehicle", 0),
            "buildings": counts.get("building", 0),
            "affected_area": affected_area,
            "estimated_affected_area_pct": affected_pct,
            "risk_level": report.damage.severity_level.value,
            "priority": priority,
            "detection_source": (
                "MIXED"
                if simulated_count and real_count
                else "SIMULATED"
                if simulated_count
                else report.vision.data_origin.value.upper()
            ),
            "simulated_objects": simulated_count,
    }

    st.subheader("Structured Disaster Assessment")
    if simulated_count:
            st.warning(
                f"{simulated_count} demo marker(s) are simulated and are not model predictions."
            )
    st.json(assessment)
    if flood is not None and flood.flood_overlay_path:
            st.caption(
                f"Affected area estimate: {affected_pct:.1f}% of the image "
                f"({flood.data_origin.value.upper()}; {flood.method_name})."
            )
    else:
            st.caption("Affected zone is an image-based estimate; geospatial boundaries need image coordinates.")


def render_severity_evidence_chart(report: MissionReport) -> None:
    factors = report.damage.evidence_table
    if not factors:
        st.markdown(state_card("empty", "No Evidence Table", "Severity factors unavailable."), unsafe_allow_html=True)
        return
    fig = go.Figure(
        go.Bar(
            x=[f.contribution for f in factors],
            y=[f.factor for f in factors],
            orientation="h",
            marker_color="#3DA5FF",
            text=[f"+{f.contribution:.1f}" for f in factors],
            textposition="auto",
        )
    )
    fig.update_layout(
        title="Severity Score Contributions",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color="#EAF0FF",
        height=270,
        margin=dict(l=10, r=10, t=36, b=10),
    )
    st.plotly_chart(fig, use_container_width=True)


def render_georef_accuracy_panel(report: MissionReport) -> None:
    ev = report.georef_eval
    if not ev.evaluated or ev.mean_error_m is None:
        st.markdown(state_card("empty", ev.status_label, ev.note), unsafe_allow_html=True)
        return
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number+delta",
            value=ev.mean_error_m,
            delta={"reference": ev.target_error_m, "decreasing": {"color": "#2ED47A"}},
            title={"text": f"Mean Error (m) vs {ev.target_error_m:.0f}m Target"},
            gauge={
                "axis": {"range": [0, max(20.0, ev.max_error_m or 20.0)]},
                "bar": {"color": "#2ED47A" if ev.meets_target else "#FF3B3B"},
                "threshold": {"line": {"color": "#FFC31F", "width": 3}, "value": ev.target_error_m},
            },
        )
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        font_color="#EAF0FF",
        height=250,
        margin=dict(l=15, r=15, t=40, b=10),
    )
    st.plotly_chart(fig, use_container_width=True)
    st.caption(
        f"Matched: {ev.matched_count} | Median: {ev.median_error_m}m | RMSE: {ev.rmse_m}m | <=10m: {ev.pct_within_10m}%"
    )


def render_media_preview(report: MissionReport, extra_media: dict[str, Any] | None = None) -> None:
    extra_media = extra_media or {}
    ann = report.vision.annotated_media_path
    if ann and Path(ann).exists():
        if ann.lower().endswith(".mp4"):
            st.video(ann)
        else:
            st.image(ann, caption="Annotated Vision Output", use_container_width=True)
    else:
        st.markdown(
            state_card("empty", "No Annotated Media", "Run detection on an image or video to preview annotated output."),
            unsafe_allow_html=True,
        )
    flood_ov = report.damage.flood_assessment.flood_overlay_path if report.damage.flood_assessment else None
    if flood_ov and Path(flood_ov).exists():
        st.image(flood_ov, caption="Flood Heuristic Overlay (ESTIMATED)", use_container_width=True)
    diff_img = extra_media.get("diff_image_path") or (
        report.damage.change_detection.diff_image_path if report.damage.change_detection else None
    )
    if diff_img and Path(diff_img).exists():
        st.image(diff_img, caption="Pre/Post Temporal Change (ESTIMATED)", use_container_width=True)


def render_detection_table(report: MissionReport) -> None:
    summary = report.gnss_summary
    st.subheader("NavIC / GNSS Positioning")
    if summary is None:
        st.caption("No receiver positioning telemetry was uploaded.")
    else:
        accuracy = (
            f"{summary.minimum_reported_horizontal_accuracy_m:.2f} m"
            if summary.minimum_reported_horizontal_accuracy_m is not None
            else "Not reported"
        )
        sigma = (
            f"{summary.minimum_reported_horizontal_sigma_m:.2f} m (1σ)"
            if summary.minimum_reported_horizontal_sigma_m is not None
            else "Not reported"
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Receiver": summary.receiver_model or "Not identified",
                        "Position source": summary.positioning_source,
                        "NMEA checksum status": summary.nmea_checksum_status,
                        "Reported constellations": ", ".join(summary.constellations) or "Not identified",
                        "Fixes explicitly valid": summary.valid_fix_count,
                        "GNSS epochs": summary.record_count,
                        "Max satellites used": summary.max_satellites_used,
                        "Max satellites in view": summary.max_satellites_in_view,
                        "Median HDOP": summary.median_hdop,
                        "Latest receiver altitude": (
                            f"{summary.last_reported_altitude_m:.2f} m {summary.altitude_reference}"
                            if summary.last_reported_altitude_m is not None
                            else "Not reported"
                        ),
                        "Reported horizontal accuracy": accuracy,
                        "Horizontal sigma": sigma,
                        "UTC range": (
                            f"{summary.first_timestamp} — {summary.last_timestamp}"
                            if summary.first_timestamp and summary.last_timestamp
                            else "Unavailable"
                        ),
                    }
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
        for warning in summary.warnings:
            st.warning(warning)

    dets = report.vision.detections
    if not dets:
        st.markdown(state_card("empty", "No Detections", "0 objects detected."), unsafe_allow_html=True)
        return
    rows = [
        {
            "ID": d.id,
            "Class": d.class_name,
            "Timestamp source": d.timestamp_source,
            "Conf": round(d.confidence, 2),
            "Lat": d.lat,
            "Lon": d.lon,
            "Position source": d.positioning_source,
            "Constellations": ", ".join(d.gnss_constellations) or "Not identified",
            "Fix valid": d.gnss_fix_valid,
            "Fix quality": d.gnss_fix_quality,
            "Fix type": d.gnss_fix_type,
            "Receiver altitude (m)": d.gnss_altitude_m,
            "Altitude reference": d.altitude_reference,
            "Satellites used": d.gnss_satellites_used,
            "HDOP": d.gnss_hdop,
            "Reported accuracy (m)": d.gnss_horizontal_accuracy_m,
            "Horizontal sigma (m)": d.gnss_horizontal_sigma_m,
            "Ground-truth error (m)": (
                f"{d.ground_truth_error_m:.2f}"
                if report.georef_eval.evaluated and d.ground_truth_error_m is not None
                else "Not evaluated"
            ),
            "NMEA checksum status": d.nmea_checksum_status,
            "Coord Status": d.coord_status.value.upper(),
            "Reason": d.coord_reason,
            "Origin": d.data_origin.value.upper(),
        }
        for d in dets
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def render_agent_trace(report: MissionReport) -> None:
    trace = report.emergency_plan.trace_log
    if not trace:
        st.markdown(state_card("empty", "No Agent Trace", "Orchestrator has not run."), unsafe_allow_html=True)
        return
    rows = [
        {
            "Agent": t.agent_name,
            "Mode": t.mode_label,
            "Status": t.status.upper(),
            "ms": t.duration_ms,
            "Summary": t.summary,
        }
        for t in trace
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def render_dashboard(
    report: Optional[MissionReport] = None,
    approval_state: Optional[dict[str, str]] = None,
    extra_media: Optional[dict[str, Any]] = None,
    export_panel_fn: Optional[Callable[[MissionReport, dict[str, str]], None]] = None,
    background_effects: bool = True,
) -> None:
    """Render full RESQ AI Command Center dashboard."""
    inject_theme(background_effects=background_effects)
    if report is None:
        report = build_sample_mission_report()
    if approval_state is None:
        approval_state = {}

    render_top_bar(report)
    sample_data_banner(report.using_sample_data)
    render_kpi_row(report)
    st.markdown(animated_visual_modes(), unsafe_allow_html=True)
    render_assessment_report(report)

    col_map, col_rec = st.columns([8, 4])
    with col_map:
        st.subheader("Geospatial Impact Visualization")
        render_map_hero(report)
    with col_rec:
        render_priority_and_recommendations(report, approval_state)

    c_vid, c_sev, c_geo = st.columns(3)
    with c_vid:
        st.subheader("Annotated Feed & Overlays")
        render_media_preview(report, extra_media)
    with c_sev:
        st.subheader("Severity Evidence")
        render_severity_evidence_chart(report)
    with c_geo:
        st.subheader("Georeferencing Accuracy")
        render_georef_accuracy_panel(report)

    t_det, t_agt, t_exp = st.tabs(["📋 Detection Records", "🤖 Agent Trace Log", "📦 Exports & Reports"])
    with t_det:
        render_detection_table(report)
    with t_agt:
        render_agent_trace(report)
    with t_exp:
        if export_panel_fn is not None:
            export_panel_fn(report, approval_state)
        else:
            st.info("Export panel available when wired in app.py.")
