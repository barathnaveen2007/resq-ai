"""Interactive Folium hero map with honest coordinate status styling."""

from __future__ import annotations

import html
import math

import folium
import pandas as pd
import streamlit as st
from branca.element import MacroElement
from jinja2 import Template
from streamlit_folium import st_folium

from agents.schemas import CoordStatus, MissionReport
from ui.components import state_card

MISSION_AREA_CENTER = [13.0067, 80.2570]

_ROUTE_COLORS = {
    "accessible": "#2ED47A",
    "partially_blocked": "#FFC31F",
    "blocked": "#FF3B3B",
}


class _TileErrorFallback(MacroElement):
    """Switch to OpenStreetMap when the preferred basemap reports tile errors."""

    _template = Template(
        """
        {% macro script(this, kwargs) %}
        var map = {{this._parent.get_name()}};
        {{this.primary.get_name()}}.on('tileerror', function() {
            if (!map.hasLayer({{this.fallback.get_name()}})) {
                map.removeLayer({{this.primary.get_name()}});
                {{this.fallback.get_name()}}.addTo(map);
            }
        });
        {% endmacro %}
        """
    )

    def __init__(self, primary: folium.TileLayer, fallback: folium.TileLayer) -> None:
        super().__init__()
        self._name = "TileErrorFallback"
        self.primary = primary
        self.fallback = fallback


def _format_location(lat: float, lon: float) -> str:
    return f"{lat:.6f}, {lon:.6f}"


def _valid_lat_lon(lat: object, lon: object) -> bool:
    if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
        return False
    return (
        math.isfinite(lat)
        and math.isfinite(lon)
        and -90 <= lat <= 90
        and -180 <= lon <= 180
    )


def _valid_route_coordinates(route_coordinates: list[list[float]]) -> list[list[float]]:
    if len(route_coordinates) < 2:
        return []
    if any(
        len(coordinate) < 2
        or not _valid_lat_lon(coordinate[1], coordinate[0])
        for coordinate in route_coordinates
    ):
        return []
    return [[float(coordinate[1]), float(coordinate[0])] for coordinate in route_coordinates]


def invalid_map_coordinate_count(report: MissionReport) -> int:
    """Count invalid coordinates that would otherwise be included in the map."""
    invalid = sum(
        1
        for detection in report.vision.detections
        if detection.coord_status in (CoordStatus.ESTIMATED, CoordStatus.VERIFIED)
        and detection.lat is not None
        and detection.lon is not None
        and not _valid_lat_lon(detection.lat, detection.lon)
    )
    invalid += sum(
        1
        for facility in report.geospatial.facilities
        if not _valid_lat_lon(facility.lat, facility.lon)
    )
    invalid += sum(
        1
        for route in report.geospatial.routes
        if route.coordinates
        and (
            len(route.coordinates) < 2
            or any(
                len(coordinate) < 2
                or not _valid_lat_lon(coordinate[1], coordinate[0])
                for coordinate in route.coordinates
            )
        )
    )
    return invalid


def map_accessibility_rows(report: MissionReport) -> list[dict[str, str]]:
    """Return a text alternative for map features and their coordinate status."""
    rows: list[dict[str, str]] = []
    for detection in report.vision.detections:
        location = (
            _format_location(detection.lat, detection.lon)
            if detection.coord_status in (CoordStatus.ESTIMATED, CoordStatus.VERIFIED)
            and detection.lat is not None
            and detection.lon is not None
            else "Coordinates unavailable"
        )
        rows.append(
            {
                "Feature": f"Detection {detection.id}",
                "Type": detection.class_name,
                "Status": detection.coord_status.value.upper(),
                "Location": location,
            }
        )
    for facility in report.geospatial.facilities:
        rows.append(
            {
                "Feature": facility.name,
                "Type": facility.facility_type,
                "Status": "PROVIDED",
                "Location": _format_location(facility.lat, facility.lon),
            }
        )
    for route in report.geospatial.routes:
        path_coordinates = "; ".join(
            _format_location(coordinate[1], coordinate[0])
            for coordinate in route.coordinates
            if len(coordinate) >= 2
        )
        rows.append(
            {
                "Feature": route.name,
                "Type": "Road",
                "Status": route.status.upper(),
                "Location": path_coordinates or "No path coordinates available",
            }
        )
    flood = report.damage.flood_assessment
    if flood and flood.flood_polygons_geojson:
        area_summary = f"Estimated flooded area: {flood.flooded_area_pct:.1f}% of imagery"
        if flood.flooded_area_m2 is not None:
            area_summary += f" ({flood.flooded_area_m2:.1f} m²)"
        rows.append(
            {
                "Feature": "Estimated flood extent",
                "Type": "Flood overlay",
                "Status": flood.data_origin.value.upper(),
                "Location": area_summary,
            }
        )
    return rows


def build_disaster_map(
    report: MissionReport,
    show_flood: bool = True,
    show_roads: bool = True,
    show_facilities: bool = True,
    theme: str = "dark",
) -> folium.Map:
    """Build a themed Folium map and omit unavailable or invalid coordinates."""
    plotted_dets = [
        d for d in report.vision.detections
        if d.coord_status in (CoordStatus.ESTIMATED, CoordStatus.VERIFIED)
        and d.lat is not None
        and d.lon is not None
        and _valid_lat_lon(d.lat, d.lon)
    ]
    plotted_facilities = [
        facility
        for facility in report.geospatial.facilities
        if _valid_lat_lon(facility.lat, facility.lon)
    ]
    plotted_routes = [
        (route, _valid_route_coordinates(route.coordinates))
        for route in report.geospatial.routes
    ]
    plotted_routes = [(route, points) for route, points in plotted_routes if points]
    pts = [(float(d.lat), float(d.lon)) for d in plotted_dets]
    pts.extend((float(f.lat), float(f.lon)) for f in plotted_facilities)
    pts.extend(point for _, route_points in plotted_routes for point in route_points)
    center = (
        [sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)]
        if pts
        else MISSION_AREA_CENTER
    )

    m = folium.Map(location=center, zoom_start=15, tiles=None, control_scale=True)
    normalized_theme = theme.lower()
    if normalized_theme not in {"dark", "light"}:
        raise ValueError("Map theme must be either 'dark' or 'light'.")
    tile_style = "dark_all" if normalized_theme == "dark" else "light_all"
    preferred_tiles = folium.TileLayer(
        tiles=f"https://{{s}}.basemaps.cartocdn.com/{tile_style}/{{z}}/{{x}}/{{y}}{{r}}.png",
        name="Dark basemap" if normalized_theme == "dark" else "Light basemap",
        attr=(
            '&copy; <a href="https://www.openstreetmap.org/copyright">'
            'OpenStreetMap</a> contributors &copy; '
            '<a href="https://carto.com/attributions">CARTO</a>'
        ),
        subdomains="abcd",
        show=True,
    ).add_to(m)
    fallback_tiles = folium.TileLayer(
        tiles="OpenStreetMap",
        name="OpenStreetMap fallback",
        show=False,
    ).add_to(m)
    m.add_child(_TileErrorFallback(preferred_tiles, fallback_tiles))

    # Flood overlay
    flood = report.damage.flood_assessment
    if show_flood and flood and flood.flood_polygons_geojson:
        folium.GeoJson(
            flood.flood_polygons_geojson,
            name="Estimated Flood Extent",
            style_function=lambda _: {
                "fillColor": "#3DA5FF",
                "color": "#3DA5FF",
                "weight": 1.5,
                "fillOpacity": 0.25,
            },
        ).add_to(m)

    # Roads
    if show_roads:
        for route, latlons in plotted_routes:
            col = _ROUTE_COLORS.get(route.status, "#A9B6D3")
            folium.PolyLine(
                latlons,
                color=col,
                weight=4,
                opacity=0.85,
                tooltip=(
                    f"{html.escape(route.name, quote=True)} "
                    f"({html.escape(route.status.upper(), quote=True)})"
                ),
            ).add_to(m)

    # Facilities
    if show_facilities:
        for fac in plotted_facilities:
            fcol = "#2ED47A" if fac.facility_type == "hospital" else ("#3DA5FF" if fac.facility_type == "shelter" else "#FFC31F")
            folium.CircleMarker(
                location=[fac.lat, fac.lon],
                radius=7,
                color=fcol,
                fill=True,
                fill_color=fcol,
                fill_opacity=0.85,
                tooltip=(
                    f"{html.escape(fac.name, quote=True)} "
                    f"[{html.escape(fac.facility_type, quote=True)}]"
                ),
            ).add_to(m)

    # Georeferenced detections (dashed ring = estimated, solid ring = verified)
    for det in plotted_dets:
        is_verified = det.coord_status == CoordStatus.VERIFIED
        color = "#FF3B3B" if det.class_name == "person" else ("#FF7A1A" if det.class_name == "vehicle" else "#FFC31F")
        folium.CircleMarker(
            location=[det.lat, det.lon],
            radius=9,
            color=color,
            weight=3,
            dash_array=None if is_verified else "5, 5",
            fill=True,
            fill_color=color,
            fill_opacity=0.55,
            popup=folium.Popup(
                f"<b>{html.escape(det.class_name.upper(), quote=True)}</b> "
                f"({html.escape(det.id, quote=True)})<br/>"
                f"Conf: {det.confidence:.2f}<br/>"
                f"Status: {html.escape(det.coord_status.value.upper(), quote=True)}<br/>"
                f"GNSS: {html.escape(det.positioning_source, quote=True)}<br/>"
                f"Constellations: {html.escape(', '.join(det.gnss_constellations) or 'Not identified', quote=True)}<br/>"
                f"Fix quality: {html.escape(str(det.gnss_fix_quality) if det.gnss_fix_quality is not None else 'Not reported', quote=True)}<br/>"
                f"NMEA checksum: {html.escape(det.nmea_checksum_status, quote=True)}<br/>"
                f"Receiver altitude: {html.escape(f'{det.gnss_altitude_m:.2f} m {det.altitude_reference}' if det.gnss_altitude_m is not None else 'Not reported', quote=True)}<br/>"
                f"HDOP: {html.escape(f'{det.gnss_hdop:.2f}' if det.gnss_hdop is not None else 'Not reported', quote=True)}<br/>"
                f"Ground-truth error: {html.escape(f'{det.ground_truth_error_m:.2f} m' if report.georef_eval.evaluated and det.ground_truth_error_m is not None else 'Not evaluated', quote=True)}<br/>"
                f"Origin: {html.escape(det.data_origin.value.upper(), quote=True)}",
                max_width=240,
            ),
            tooltip=(
                f"{html.escape(det.class_name, quote=True)} "
                f"({html.escape(det.coord_status.value, quote=True)})"
            ),
        ).add_to(m)

    folium.LayerControl(collapsed=True).add_to(m)
    return m


def render_map_hero(report: MissionReport) -> None:
    """Render interactive map hero tile with layer toggles."""
    c1, c2, c3 = st.columns(3)
    show_flood = c1.checkbox("Flood Heuristic", value=True, key="layer_flood")
    show_roads = c2.checkbox("Road Access", value=True, key="layer_roads")
    show_fac = c3.checkbox("Facilities", value=True, key="layer_fac")

    theme = st.get_option("theme.base") or "light"
    try:
        with st.spinner("Loading interactive map..."):
            m = build_disaster_map(
                report,
                show_flood=show_flood,
                show_roads=show_roads,
                show_facilities=show_fac,
                theme=theme,
            )
            st_folium(m, height=480, use_container_width=True, returned_objects=[])
    except (TypeError, ValueError) as exc:
        st.markdown(
            state_card("error", "Map unavailable", f"Could not build the map: {exc}"),
            unsafe_allow_html=True,
        )
        return
    if not mappable_coordinates(report):
        st.info("No georeferenced points available - showing base map only")
    invalid_count = invalid_map_coordinate_count(report)
    if invalid_count:
        st.warning(
            f"Skipped {invalid_count} map feature(s) with invalid coordinate values."
        )
    unavail = sum(1 for d in report.vision.detections if d.coord_status == CoordStatus.UNAVAILABLE)
    st.caption(
        f"Map legend: Solid ring = VERIFIED | Dashed ring = ESTIMATED | "
        f"{unavail} detection(s) with UNAVAILABLE coordinates omitted from map (listed in table)."
    )
    if st.checkbox("Show map data in table form", key="map_text_alternative"):
        st.caption(
            "Text alternative for detections, facilities, and road path coordinates. "
            "Unavailable detection coordinates are shown explicitly."
        )
        rows = map_accessibility_rows(report)
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.info("No mapped features are available.")


def mappable_coordinates(report: MissionReport) -> list[tuple[float, float]]:
    """Return all valid point and route coordinates that can be drawn."""
    coordinates = [
        (float(detection.lat), float(detection.lon))
        for detection in report.vision.detections
        if detection.coord_status in (CoordStatus.ESTIMATED, CoordStatus.VERIFIED)
        and detection.lat is not None
        and detection.lon is not None
        and _valid_lat_lon(detection.lat, detection.lon)
    ]
    coordinates.extend(
        (float(facility.lat), float(facility.lon))
        for facility in report.geospatial.facilities
        if _valid_lat_lon(facility.lat, facility.lon)
    )
    for route in report.geospatial.routes:
        coordinates.extend(_valid_route_coordinates(route.coordinates))
    return coordinates
