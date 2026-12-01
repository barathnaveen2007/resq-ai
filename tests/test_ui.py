"""Unit tests for Lane E UI theme, components, and Folium map builder."""

from agents.schemas import CoordStatus
from sample_data.sample_scenario import build_sample_mission_report
from ui.components import badge, kpi, severity_pill, state_card
from ui.map_view import build_disaster_map
from ui.theme import get_theme_css


def test_theme_css_contains_palette_and_a11y():
    css = get_theme_css()
    assert "#060B18" in css
    assert "prefers-reduced-motion" in css
    assert "prefers-reduced-transparency" in css


def test_components_render_accessible_badges():
    pill = severity_pill("Critical")
    assert "CRITICAL" in pill and "▲" in pill
    b = badge("SAMPLE", "sample")
    assert "SAMPLE" in b
    k = kpi("People", "2", "1 in hazard", origin_tag="REAL")
    assert "People" in k and "REAL" in k
    sc = state_card("empty", "None", "No data")
    assert "No data" in sc


def test_map_excludes_unavailable_detections():
    report = build_sample_mission_report()
    assert any(d.coord_status == CoordStatus.UNAVAILABLE for d in report.vision.detections)
    fmap = build_disaster_map(report)
    html_out = fmap.get_root().render()
    assert "smp-det-01" in html_out
    assert "smp-det-03" not in html_out
