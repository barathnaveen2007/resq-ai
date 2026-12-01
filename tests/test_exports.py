"""Unit tests for JSON, CSV, GeoJSON, Markdown, and PDF exporters."""

import csv
import io
import json

from sample_data.sample_scenario import build_sample_mission_report
from exports.exporters import (
    export_detections_csv,
    export_geojson,
    export_json,
    export_markdown_report,
    export_pdf_report,
)


def test_export_json_valid():
    report = build_sample_mission_report()
    raw = export_json(report)
    data = json.loads(raw)
    assert data["mission_id"] == report.mission_id
    assert data["vision"]["detections"][0]["class"] == "person"


def test_export_csv_includes_unavailable_and_headers():
    report = build_sample_mission_report()
    report.vision.detections[0] = report.vision.detections[0].model_copy(
        update={
            "positioning_source": "NMEA 0183 (GGA, GSA)",
            "gnss_constellations": ["NavIC"],
            "gnss_fix_quality": 4,
            "ground_truth_error_m": 1.25,
        }
    )
    raw = export_detections_csv(report)
    rows = list(csv.DictReader(io.StringIO(raw)))
    assert len(rows) == 3
    statuses = {r["id"]: r["coord_status"] for r in rows}
    assert statuses["smp-det-03"] == "unavailable"
    first = next(row for row in rows if row["id"] == "smp-det-01")
    assert first["positioning_source"] == "NMEA 0183 (GGA, GSA)"
    assert first["gnss_constellations"] == "NavIC"
    assert first["ground_truth_error_m"] == "1.25"


def test_export_geojson_excludes_unavailable_coords():
    report = build_sample_mission_report()
    raw = export_geojson(report)
    gj = json.loads(raw)
    assert gj["type"] == "FeatureCollection"
    det_features = [
        f for f in gj["features"] if f["properties"].get("feature_category") == "detection"
    ]
    assert len(det_features) == 2
    assert gj["properties"]["unavailable_coord_detections_omitted"] == 1


def test_export_markdown_and_pdf():
    report = build_sample_mission_report()
    md = export_markdown_report(report, approval_state={"rec-01": "approved"})
    assert "Recommendation only, human decision required" in md
    assert "APPROVED" in md

    pdf_bytes = export_pdf_report(report, approval_state={"rec-01": "approved"})
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 800
