"""Unit tests for Lane E UI theme, components, and Folium map builder."""

from pathlib import Path

from agents.schemas import CoordStatus
from sample_data.sample_scenario import build_sample_mission_report
from ui.components import animated_visual_modes, badge, kpi, severity_pill, state_card, tile
from ui.map_view import build_disaster_map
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


def test_theme_css_supports_tablet_phone_and_keyboard_use():
    css = get_theme_css()
    assert "@media (max-width: 1199px)" in css
    assert "@media (max-width: 700px)" in css
    assert '[data-testid="stHorizontalBlock"] > [data-testid="stColumn"]' in css
    assert ".stApp :focus-visible" in css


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


def test_state_cards_announce_errors_and_loading_state():
    error = state_card("error", "Assessment failed", "Try again.")
    loading = state_card("loading", "Working", "Please wait.")

    assert 'role="alert"' in error
    assert 'role="status" aria-busy="true"' in loading


def test_component_accessible_text_is_html_escaped():
    payload = '<img src=x onerror="alert(1)">'

    rendered = badge(payload)

    assert payload not in rendered
    assert "&lt;img" in rendered


def test_app_startup_renders_empty_state_and_accessible_controls():
    from streamlit.testing.v1 import AppTest

    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py").run(timeout=30)
    rendered_markdown = "\n".join(element.value for element in app.markdown)

    assert len(app.exception) == 0
    assert any(radio.label == "Data Source" for radio in app.radio)
    assert "No Mission Loaded" in rendered_markdown
    assert 'role="status"' in rendered_markdown


def test_map_excludes_unavailable_detections():
    report = build_sample_mission_report()
    assert any(d.coord_status == CoordStatus.UNAVAILABLE for d in report.vision.detections)
    fmap = build_disaster_map(report)
    html_out = fmap.get_root().render()
    assert "smp-det-01" in html_out
    assert "smp-det-03" not in html_out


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
