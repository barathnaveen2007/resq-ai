"""Exporters for RESQ AI mission reports and georeferenced detections."""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from fpdf import FPDF

from agents.schemas import CoordStatus, MissionReport


def _latin1_safe(text: str) -> str:
    """Normalize common Unicode punctuation to ASCII for core PDF Helvetica font."""
    replacements = {
        "\u2014": "--",
        "\u2013": "-",
        "\u2264": "<=",
        "\u2265": ">=",
        "\u00d7": "x",
        "\u2022": "*",
        "\u00b1": "+/-",
        "\u2192": "->",
    }
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text.encode("latin-1", errors="replace").decode("latin-1")


def export_json(report: MissionReport) -> str:
    """Serialize full MissionReport to formatted JSON preserving field aliases."""
    return json.dumps(report.model_dump(mode="json", by_alias=True), indent=2)


def export_detections_csv(report: MissionReport) -> str:
    """Export all detection records (including unavailable ones) to CSV."""
    buf = io.StringIO()
    fieldnames = [
        "id",
        "source_file",
        "frame_index",
        "timestamp",
        "timestamp_source",
        "class",
        "confidence",
        "bbox_xyxy",
        "lat",
        "lon",
        "alt",
        "coord_status",
        "coord_reason",
        "est_error_m",
        "ground_truth_error_m",
        "positioning_source",
        "gnss_fix_valid",
        "gnss_fix_quality",
        "gnss_fix_type",
        "gnss_altitude_m",
        "altitude_reference",
        "gnss_constellations",
        "gnss_satellites_used",
        "gnss_satellites_in_view",
        "gnss_hdop",
        "gnss_horizontal_sigma_m",
        "gnss_horizontal_accuracy_m",
        "nmea_checksums",
        "nmea_checksum_status",
        "data_origin",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    for det in report.vision.detections:
        row = det.model_dump(mode="json", by_alias=True)
        row["bbox_xyxy"] = json.dumps(row["bbox_xyxy"])
        row["gnss_constellations"] = ", ".join(row["gnss_constellations"])
        row["nmea_checksums"] = ", ".join(row["nmea_checksums"])
        writer.writerow({k: row.get(k) for k in fieldnames})
    return buf.getvalue()


def export_geojson(report: MissionReport) -> str:
    """Export georeferenced detections and flood zones as RFC 7946 GeoJSON."""
    features: list[dict[str, Any]] = []
    unavailable_count = 0

    for det in report.vision.detections:
        if det.coord_status == CoordStatus.UNAVAILABLE or det.lat is None or det.lon is None:
            unavailable_count += 1
            continue
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [det.lon, det.lat],
                },
                "properties": {
                    "id": det.id,
                    "feature_category": "detection",
                    "source_file": det.source_file,
                    "frame_index": det.frame_index,
                    "timestamp": det.timestamp,
                    "timestamp_source": det.timestamp_source,
                    "class": det.class_name,
                    "confidence": det.confidence,
                    "bbox_xyxy": det.bbox_xyxy,
                    "alt_m": det.alt,
                    "coord_status": det.coord_status.value,
                    "coord_reason": det.coord_reason,
                    "est_error_m": det.est_error_m,
                    "ground_truth_error_m": det.ground_truth_error_m,
                    "positioning_source": det.positioning_source,
                    "gnss_fix_valid": det.gnss_fix_valid,
                    "gnss_fix_quality": det.gnss_fix_quality,
                    "gnss_fix_type": det.gnss_fix_type,
                    "gnss_altitude_m": det.gnss_altitude_m,
                    "altitude_reference": det.altitude_reference,
                    "gnss_constellations": det.gnss_constellations,
                    "gnss_satellites_used": det.gnss_satellites_used,
                    "gnss_satellites_in_view": det.gnss_satellites_in_view,
                    "gnss_hdop": det.gnss_hdop,
                    "gnss_horizontal_sigma_m": det.gnss_horizontal_sigma_m,
                    "gnss_horizontal_accuracy_m": det.gnss_horizontal_accuracy_m,
                    "nmea_checksums": det.nmea_checksums,
                    "nmea_checksum_status": det.nmea_checksum_status,
                    "data_origin": det.data_origin.value,
                },
            }
        )

    flood = report.damage.flood_assessment
    if flood and flood.flood_polygons_geojson:
        for feat in flood.flood_polygons_geojson.get("features", []):
            props = dict(feat.get("properties") or {})
            props.setdefault("feature_category", "estimated_flood_zone")
            props.setdefault("data_origin", flood.data_origin.value)
            features.append(
                {
                    "type": "Feature",
                    "geometry": feat.get("geometry"),
                    "properties": props,
                }
            )

    collection = {
        "type": "FeatureCollection",
        "properties": {
            "mission_id": report.mission_id,
            "mission_name": report.mission_name,
            "generated_at": report.generated_at,
            "data_origin": report.data_origin.value,
            "georeferenced_detections": len(
                [f for f in features if f["properties"].get("feature_category") == "detection"]
            ),
            "unavailable_coord_detections_omitted": unavailable_count,
        },
        "features": features,
    }
    return json.dumps(collection, indent=2)


def export_markdown_report(
    report: MissionReport, approval_state: dict[str, str] | None = None
) -> str:
    """Render structured Markdown situation report."""
    approval_state = approval_state or {}
    lines: list[str] = [
        f"# RESQ AI Situation Report — {report.mission_name}",
        "",
        f"- **Mission ID**: `{report.mission_id}`",
        f"- **Generated At**: `{report.generated_at}`",
        f"- **Data Origin**: `{report.data_origin.value.upper()}`"
        + (" (SAMPLE GIS/Scenario Data Active)" if report.using_sample_data else ""),
        f"- **AI Mode**: {report.emergency_plan.ai_mode_summary}",
        "",
        "## 1. Executive Summary",
        report.emergency_plan.executive_summary or report.damage.summary,
        "",
        "## 2. Vision & Object Detection",
        f"- **Model**: `{report.vision.model_name}` (`{report.vision.backend}`)",
        f"- **Inference Speed**: `{report.vision.inference_fps:.1f} FPS` (`{report.vision.avg_latency_ms:.1f} ms/frame`)",
        f"- **Aerial Building Capability**: `{report.vision.can_detect_aerial_buildings}` — {report.vision.capability_notice}",
        f"- **Counts**: `{json.dumps(report.vision.counts_by_class)}`",
        "",
        "## 3. Georeferencing & 10m Target Evaluation",
        f"- **Status**: {report.georef_eval.status_label}",
    ]
    if report.georef_eval.evaluated and report.georef_eval.mean_error_m is not None:
        lines.extend(
            [
                f"- **Matched Points**: {report.georef_eval.matched_count}",
                f"- **Mean Error**: {report.georef_eval.mean_error_m:.2f} m (Target <= {report.georef_eval.target_error_m:.1f} m: {'PASS' if report.georef_eval.meets_target else 'FAIL'})",
                f"- **Median / RMSE / Max**: {report.georef_eval.median_error_m:.2f} m / {report.georef_eval.rmse_m:.2f} m / {report.georef_eval.max_error_m:.2f} m",
                f"- **Within 10 m**: {report.georef_eval.pct_within_10m:.1f}%",
            ]
        )
    else:
        lines.append(f"- **Note**: {report.georef_eval.note}")

    if report.gnss_summary:
        gnss = report.gnss_summary
        accuracy = (
            f"{gnss.minimum_reported_horizontal_accuracy_m:.2f} m"
            if gnss.minimum_reported_horizontal_accuracy_m is not None
            else "not reported"
        )
        sigma = (
            f"{gnss.minimum_reported_horizontal_sigma_m:.2f} m (1-sigma)"
            if gnss.minimum_reported_horizontal_sigma_m is not None
            else "not reported"
        )
        lines.extend(
            [
                "",
                "### Receiver Positioning",
                f"- **Source / receiver**: {gnss.positioning_source} / {gnss.receiver_model or 'not identified'}",
                f"- **Reported constellations**: {', '.join(gnss.constellations) or 'not identified'}",
                f"- **NMEA checksum validation**: {gnss.nmea_checksum_status}",
                f"- **Explicitly valid fixes**: {gnss.valid_fix_count}/{gnss.record_count}",
                f"- **Median HDOP**: {gnss.median_hdop if gnss.median_hdop is not None else 'not reported'}",
                f"- **Reported horizontal accuracy**: {accuracy}",
                f"- **Horizontal sigma**: {sigma}",
                f"- **Latest receiver altitude**: {gnss.last_reported_altitude_m} m {gnss.altitude_reference}"
                if gnss.last_reported_altitude_m is not None
                else "- **Latest receiver altitude**: not reported",
            ]
        )

    lines.extend(
        [
            "",
            "## 4. Damage & Severity Assessment",
            f"- **Severity**: **{report.damage.severity_level.value}** (`{report.damage.severity_score:.1f}/100`)",
            f"- **People in Hazard**: {report.damage.people_in_hazard_count} | **Vehicles in Hazard**: {report.damage.vehicles_in_hazard_count} | **Affected Buildings**: {report.damage.affected_buildings_count}",
        ]
    )
    if report.damage.flood_assessment:
        fa = report.damage.flood_assessment
        lines.append(
            f"- **Flood Heuristic (`{fa.data_origin.value.upper()}`)**: {fa.flooded_area_pct:.1f}% ({fa.method_name}). *Limits*: {fa.limitations}"
        )
    if report.damage.change_detection:
        cd = report.damage.change_detection
        lines.append(f"- **Temporal Change**: {cd.summary}")

    lines.extend(
        [
            "",
            "### Severity Evidence Table",
            "| Factor | Raw Value | Score | Weight | Contribution | Notes |",
            "|---|---|---:|---:|---:|---|",
        ]
    )
    for f in report.damage.evidence_table:
        lines.append(
            f"| {f.factor} | {f.raw_value} | {f.normalized_score:.1f} | {f.weight:.2f} | {f.contribution:.2f} | {f.notes} |"
        )

    lines.extend(
        [
            "",
            "## 5. Geospatial Intelligence & Access",
            report.geospatial.summary,
        ]
    )
    if report.geospatial.nearest_hospital:
        h = report.geospatial.nearest_hospital
        lines.append(
            f"- **Nearest Hospital**: {h.name} ({h.distance_m:.0f} m)" if h.distance_m else f"- **Nearest Hospital**: {h.name}"
        )
    if report.geospatial.nearest_shelter:
        s = report.geospatial.nearest_shelter
        lines.append(
            f"- **Nearest Shelter**: {s.name} ({s.distance_m:.0f} m)" if s.distance_m else f"- **Nearest Shelter**: {s.name}"
        )

    lines.extend(
        [
            "",
            "## 6. Emergency Recommendations *(Recommendation only, human decision required)*",
        ]
    )
    for rec in report.emergency_plan.recommendations:
        decision = approval_state.get(rec.id, rec.human_approval)
        coords = (
            f"{rec.target_lat:.5f}, {rec.target_lon:.5f}"
            if rec.target_lat is not None and rec.target_lon is not None
            else "Coordinates unavailable"
        )
        lines.extend(
            [
                f"### [{rec.priority.value.upper()}] {rec.title} (`{rec.id}`)",
                f"- **Target**: `{coords}` | **Human Decision**: `{decision.upper()}`",
                f"- **Reason**: {rec.reason}",
                f"- **Suggested Action**: {rec.suggested_action}",
                f"- **Supporting Evidence**: `{', '.join(rec.supporting_evidence)}`",
                f"- **Limitations**: {rec.limitations}",
                f"- **Notice**: {rec.notice}",
                "",
            ]
        )

    lines.extend(
        [
            "## 7. Multi-Agent Trace Log",
            "| Agent | Mode | Status | Duration (ms) | Summary |",
            "|---|---|---|---:|---|",
        ]
    )
    for tr in report.emergency_plan.trace_log:
        lines.append(
            f"| {tr.agent_name} | {tr.mode_label} | {tr.status} | {tr.duration_ms:.1f} | {tr.summary} |"
        )

    return "\n".join(lines)


def export_pdf_report(
    report: MissionReport, approval_state: dict[str, str] | None = None
) -> bytes:
    """Generate a clean downloadable PDF mission report using fpdf2."""
    approval_state = approval_state or {}
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, _latin1_safe(f"RESQ AI Situation Report: {report.mission_name}"), new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 10)
    meta_line = (
        f"Mission: {report.mission_id} | Generated: {report.generated_at} | "
        f"Origin: {report.data_origin.value.upper()} | AI: {report.emergency_plan.ai_mode_summary}"
    )
    pdf.multi_cell(0, 6, _latin1_safe(meta_line))
    pdf.ln(3)

    def _section(title: str, body: str) -> None:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, _latin1_safe(title), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)
        pdf.multi_cell(0, 5.5, _latin1_safe(body))
        pdf.ln(2)

    _section("1. Executive Summary", report.emergency_plan.executive_summary or report.damage.summary)

    vision_text = (
        f"Model: {report.vision.model_name} ({report.vision.backend}) | "
        f"FPS: {report.vision.inference_fps:.1f} | Counts: {json.dumps(report.vision.counts_by_class)}\n"
        f"Capability Notice: {report.vision.capability_notice}"
    )
    _section("2. Vision & Edge Analytics", vision_text)

    if report.georef_eval.evaluated and report.georef_eval.mean_error_m is not None:
        geo_text = (
            f"Status: {report.georef_eval.status_label} | Matched: {report.georef_eval.matched_count} | "
            f"Mean Error: {report.georef_eval.mean_error_m:.2f} m (Target <= {report.georef_eval.target_error_m:.1f} m) | "
            f"RMSE: {report.georef_eval.rmse_m:.2f} m | Within 10m: {report.georef_eval.pct_within_10m:.1f}%"
        )
    else:
        geo_text = f"Status: {report.georef_eval.status_label} -- {report.georef_eval.note}"
    _section("3. Georeferencing Evaluation", geo_text)

    dmg_lines = [
        f"Severity: {report.damage.severity_level.value} ({report.damage.severity_score:.1f}/100)",
        f"People in hazard: {report.damage.people_in_hazard_count} | Vehicles in hazard: {report.damage.vehicles_in_hazard_count} | Buildings affected: {report.damage.affected_buildings_count}",
    ]
    for f in report.damage.evidence_table:
        dmg_lines.append(
            f"  * {f.factor}: raw={f.raw_value}, weight={f.weight:.2f}, contrib={f.contribution:.2f}"
        )
    _section("4. Damage & Severity Evidence", "\n".join(dmg_lines))

    rec_lines = ["NOTICE: Recommendation only, human decision required."]
    for rec in report.emergency_plan.recommendations:
        dec = approval_state.get(rec.id, rec.human_approval).upper()
        rec_lines.append(
            f"[{rec.priority.value.upper()}] {rec.title} (Decision: {dec})\n"
            f"  Action: {rec.suggested_action}\n"
            f"  Evidence: {', '.join(rec.supporting_evidence)} | Limits: {rec.limitations}"
        )
    _section("5. Emergency Recommendations", "\n".join(rec_lines))

    return bytes(pdf.output())
