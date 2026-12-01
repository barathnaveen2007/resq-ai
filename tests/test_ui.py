"""Unit tests for Lane E UI theme, components, and Folium map builder."""

import re
from pathlib import Path
from unittest.mock import patch

from agents.schemas import CoordStatus, DataOrigin, FloodAssessment
from sample_data.sample_scenario import build_sample_mission_report
from ui.components import animated_visual_modes, badge, kpi, severity_pill, state_card, tile
from ui.map_view import (
    MISSION_AREA_CENTER,
    build_disaster_map,
    invalid_map_coordinate_count,
    map_accessibility_rows,
    render_map_hero,
)
from ui.panels import render_top_bar
from ui.theme import get_theme_css


def test_theme_css_contains_palette_and_a11y():
    css = get_theme_css()
    assert "#060B18" in css
    assert "prefers-reduced-motion" in css
    assert "prefers-reduced-transparency" in css
    assert "animation: none !important" in css
    assert "resq-flood-wave" in css
    assert "resq-radar-sweep" in css
    assert "resq-aurora-drift" in css
    assert "@media (forced-colors: active)" in css
    reduced_motion = css.split("@media (prefers-reduced-motion: reduce) {", 1)[1].split(
        "@media (prefers-reduced-transparency: reduce)", 1
    )[0]
    assert ".stButton > button:hover" in reduced_motion
    assert "transform: none !important" in reduced_motion


def test_theme_text_colors_meet_wcag_aa_on_base_background():
    css = get_theme_css()
    colors = dict(
        re.findall(r"--(bg-0|text-primary|text-secondary):\s*(#[0-9A-Fa-f]{6});", css)
    )

    def luminance(color: str) -> float:
        channels = [int(color[index : index + 2], 16) / 255 for index in (1, 3, 5)]
        linear = [
            channel / 12.92
            if channel <= 0.04045
            else ((channel + 0.055) / 1.055) ** 2.4
            for channel in channels
        ]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    background = luminance(colors["bg-0"])
    for token in ("text-primary", "text-secondary"):
        ratio = (luminance(colors[token]) + 0.05) / (background + 0.05)
        assert ratio >= 4.5, f"{token} contrast ratio is {ratio:.2f}:1"


def test_theme_css_supports_tablet_phone_and_keyboard_use():
    css = get_theme_css()
    assert "@media (max-width: 1199px)" in css
    assert "@media (max-width: 700px)" in css
    assert '[data-testid="stHorizontalBlock"] > [data-testid="stColumn"]' in css
    assert ".stApp :focus-visible" in css
    assert "z-index: -1" in css
    assert "pointer-events: none" in css
    assert ".stApp iframe" in css
    assert "animation: none !important" in get_theme_css(background_effects=False)


def test_components_render_accessible_badges():
    pill = severity_pill("Critical")
    assert "CRITICAL" in pill and "▲" in pill
    assert 'aria-label="Severity: CRITICAL"' in pill
    b = badge("SAMPLE", "sample")
    assert 'role="img"' in b and 'aria-label="SAMPLE"' in b
    k = kpi("People", "2", "1 in hazard", icon="👤", origin_tag="REAL")
    assert "People" in k and "REAL" in k and 'aria-hidden="true"' in k
    heading = tile("Map overview")
    assert "<h3" in heading and "Map overview" in heading
    sc = state_card("empty", "None", "No data")
    assert 'role="status"' in sc and "No data" in sc
    modes = animated_visual_modes()
    assert "Flood waves" in modes
    assert "Radar sweep" in modes
    assert "Aurora drift" in modes
    assert "resq-kpi-origin" in k


def test_password_gate_skips_when_unset_and_compares_configured_password():
    from app import _password_matches

    assert _password_matches("", "")
    assert _password_matches("correct horse", "correct horse")
    assert not _password_matches("wrong", "correct horse")


def test_coco_building_kpi_is_not_reported_as_zero():
    from unittest.mock import MagicMock

    from ui.panels import render_kpi_row

    report = build_sample_mission_report()
    report.vision.data_origin = DataOrigin.REAL
    report.vision.can_detect_aerial_buildings = False

    with patch("ui.panels.st.columns") as columns:
        columns.return_value = [MagicMock() for _ in range(4)]
        for column in columns.return_value:
            column.__enter__.return_value = column
            column.__exit__.return_value = False
        with patch("ui.panels.st.markdown") as markdown:
            render_kpi_row(report)

    html_rows = [call.args[0] for call in markdown.call_args_list]
    buildings = next(row for row in html_rows if "Buildings" in row)
    assert "Not supported" in buildings
    assert "aerial weights required" in buildings


def test_state_cards_announce_errors_and_loading_state():
    error = state_card("error", "Assessment failed", "Try again.")
    loading = state_card("loading", "Working", "Please wait.")

    assert 'role="alert"' in error
    assert 'role="status" aria-busy="true"' in loading


def test_component_accessible_text_is_html_escaped():
    payload = '<img src=x onerror="alert(1)">'

    badge_html = badge(payload)
    state_html = state_card("error", payload, payload)

    assert payload not in badge_html
    assert payload not in state_html
    assert "&lt;img" in badge_html
    assert "&lt;img" in state_html


def test_top_bar_uses_heading_and_escapes_mission_content():
    report = build_sample_mission_report()
    payload = '<img src=x onerror="alert(1)">'
    report.mission_name = payload
    report.mission_id = payload
    report.generated_at = payload

    with patch("ui.panels.st.markdown") as markdown:
        render_top_bar(report)

    rendered = markdown.call_args.args[0]
    assert "<h1 " in rendered
    assert payload not in rendered
    assert "&lt;img" in rendered


def test_app_startup_renders_empty_state_and_accessible_controls():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py").run(timeout=30)
    rendered_markdown = "\n".join(element.value for element in app.markdown)

    assert len(app.exception) == 0
    assert any(radio.label == "Data Source" for radio in app.radio)
    slider_values = {slider.label: slider.value for slider in app.slider}
    assert slider_values["Confidence Threshold"] == 0.25
    assert slider_values["Video Frame Stride"] == 5
    assert "No Mission Loaded" in rendered_markdown
    assert 'role="status"' in rendered_markdown


def test_dashboard_exposes_map_alternative_and_contextual_decision_help():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py")
    app.session_state["mission_report"] = build_sample_mission_report()
    app.session_state["approval_state"] = {}
    app.session_state["extra_media"] = {}
    app.run(timeout=45)

    assert len(app.exception) == 0
    map_data_checkbox = next(
        checkbox for checkbox in app.checkbox
        if checkbox.label == "Show map data in table form"
    )
    assert map_data_checkbox.value is False
    help_texts = [button.proto.help for button in app.button]
    assert any(text.startswith("Approve recommendation:") for text in help_texts)
    assert any(text.startswith("Reject recommendation:") for text in help_texts)

    map_data_checkbox.set_value(True)
    app.run(timeout=45)

    assert len(app.exception) == 0
    assert any(
        {"Feature", "Type", "Status", "Location"}.issubset(frame.value.columns)
        for frame in app.dataframe
    )


def test_map_excludes_unavailable_detections():
    report = build_sample_mission_report()
    assert any(d.coord_status == CoordStatus.UNAVAILABLE for d in report.vision.detections)
    fmap = build_disaster_map(report)
    html_out = fmap.get_root().render()
    assert "smp-det-01" in html_out
    assert "smp-det-03" not in html_out


def test_map_skips_bad_coordinates_and_counts_warning():
    report = build_sample_mission_report()
    detection = next(
        detection
        for detection in report.vision.detections
        if detection.coord_status != CoordStatus.UNAVAILABLE
    )
    report.vision.detections = [
        item.model_copy(update={"lat": 91.0, "lon": 80.0})
        if item.id == detection.id
        else item
        for item in report.vision.detections
    ]

    html_out = build_disaster_map(report).get_root().render()

    assert detection.id not in html_out
    assert invalid_map_coordinate_count(report) == 1


def test_map_coordinate_ranges_and_dark_light_tiles():
    report = build_sample_mission_report()
    detection = next(
        detection
        for detection in report.vision.detections
        if detection.coord_status != CoordStatus.UNAVAILABLE
    )
    report.vision.detections = [
        item.model_copy(update={"lat": 90.0, "lon": 180.0})
        if item.id == detection.id
        else item
        for item in report.vision.detections
    ]
    dark_html = build_disaster_map(report, theme="dark").get_root().render()
    light_html = build_disaster_map(report, theme="light").get_root().render()

    assert detection.id in dark_html
    assert "dark_all" in dark_html
    assert "light_all" in light_html
    assert "tileerror" in dark_html
    assert "OpenStreetMap" in dark_html
    assert "OpenStreetMap" in light_html


def test_map_builds_at_mission_center_with_zero_points():
    report = build_sample_mission_report()
    report.vision.detections = []
    report.geospatial.facilities = []
    report.geospatial.routes = []

    fmap = build_disaster_map(report)
    html_out = fmap.get_root().render()

    assert list(fmap.location) == MISSION_AREA_CENTER
    assert "OpenStreetMap" in html_out
    assert "CircleMarker" not in html_out


def test_map_hero_shows_base_only_state_when_no_points():
    from unittest.mock import MagicMock

    report = build_sample_mission_report()
    report.vision.detections = []
    report.geospatial.facilities = []
    report.geospatial.routes = []
    columns = [MagicMock() for _ in range(3)]
    with (
        patch("ui.map_view.st.columns", return_value=columns),
        patch("ui.map_view.st.get_option", return_value="dark"),
        patch("ui.map_view.st.spinner"),
        patch("ui.map_view.st_folium"),
        patch("ui.map_view.st.checkbox", return_value=False),
        patch("ui.map_view.st.info") as info,
        patch("ui.map_view.st.warning"),
        patch("ui.map_view.st.caption"),
    ):
        render_map_hero(report)

    info.assert_any_call("No georeferenced points available - showing base map only")


def test_map_accessibility_rows_include_unavailable_coordinates():
    report = build_sample_mission_report()
    unavailable = next(
        detection
        for detection in report.vision.detections
        if detection.coord_status == CoordStatus.UNAVAILABLE
    )
    report.vision.detections = [
        detection.model_copy(update={"lat": 13.0, "lon": 80.0})
        if detection.id == unavailable.id
        else detection
        for detection in report.vision.detections
    ]

    rows = map_accessibility_rows(report)

    assert any(
        row["Status"] == "UNAVAILABLE"
        and row["Location"] == "Coordinates unavailable"
        for row in rows
    )
    assert any(row["Type"] == "Road" for row in rows)
    assert any(row["Status"] == "PROVIDED" for row in rows)
    route = report.geospatial.routes[0]
    first_lat, first_lon = route.coordinates[0][1], route.coordinates[0][0]
    route_row = next(row for row in rows if row["Feature"] == route.name)
    assert f"{first_lat:.6f}, {first_lon:.6f}" in route_row["Location"]


def test_map_accessibility_rows_include_estimated_flood_area():
    report = build_sample_mission_report()
    report.damage.flood_assessment = FloodAssessment(
        flooded_area_pct=12.5,
        flooded_area_m2=250.0,
        flood_polygons_geojson={"type": "FeatureCollection", "features": []},
    )

    flood_row = next(
        row
        for row in map_accessibility_rows(report)
        if row["Feature"] == "Estimated flood extent"
    )

    assert flood_row["Status"] == "ESTIMATED"
    assert "12.5% of imagery" in flood_row["Location"]
    assert "250.0 m²" in flood_row["Location"]


def test_map_accessibility_rows_accept_3d_route_coordinates():
    report = build_sample_mission_report()
    route = report.geospatial.routes[0]
    route.coordinates = [[80.25, 13.0, 12.0], [80.26, 13.01]]

    route_row = next(
        row
        for row in map_accessibility_rows(report)
        if row["Feature"] == route.name
    )

    assert route_row["Location"] == "13.000000, 80.250000; 13.010000, 80.260000"


def test_map_escapes_uploaded_geojson_tooltip_content():
    report = build_sample_mission_report()
    payload = '<img src=x onerror="alert(1)">'
    report.geospatial.routes[0].name = payload
    report.geospatial.facilities[0].name = payload

    html_out = build_disaster_map(report).get_root().render()

    assert payload not in html_out


def test_map_popup_displays_reported_gnss_source_and_quality():
    report = build_sample_mission_report()
    report.vision.detections[0] = report.vision.detections[0].model_copy(
        update={
            "positioning_source": "NMEA 0183 (GGA, GSA)",
            "gnss_constellations": ["NavIC"],
            "gnss_fix_quality": 4,
            "gnss_hdop": 0.7,
            "ground_truth_error_m": 1.25,
        }
    )

    html_out = build_disaster_map(report).get_root().render()

    assert "NMEA 0183 (GGA, GSA)" in html_out
    assert "NavIC" in html_out
    assert "Ground-truth error: 1.25 m" in html_out
