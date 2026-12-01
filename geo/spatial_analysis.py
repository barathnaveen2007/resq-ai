"""Geospatial intelligence: facilities, road accessibility vs flood zones, and population."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from shapely.geometry import LineString, shape
from shapely.ops import unary_union

import config
from agents.schemas import (
    CoordStatus,
    DataOrigin,
    DetectionRecord,
    FacilityRecord,
    GeospatialResult,
    RouteAssessment,
)
from geo.eval_accuracy import geodesic_distance_m


def analyze_geospatial(
    geojson_data: dict[str, Any] | None,
    detections: list[DetectionRecord],
    flood_polygons_geojson: dict[str, Any] | None = None,
    using_sample: bool = False,
) -> GeospatialResult:
    """Analyze nearby facilities, road accessibility vs flood polygons, and population exposure."""
    if geojson_data is None:
        sample_path = config.SAMPLE_DATA_DIR / "sample_infrastructure.geojson"
        geojson_data = json.loads(sample_path.read_text(encoding="utf-8"))
        using_sample = True

    origin = DataOrigin.SAMPLE if using_sample else DataOrigin.REAL

    geo_pts = [
        (d.lat, d.lon)
        for d in detections
        if d.coord_status != CoordStatus.UNAVAILABLE and d.lat is not None and d.lon is not None
    ]
    ref_lat = sum(p[0] for p in geo_pts) / len(geo_pts) if geo_pts else None
    ref_lon = sum(p[1] for p in geo_pts) / len(geo_pts) if geo_pts else None

    flood_shapes = []
    if flood_polygons_geojson:
        for feat in flood_polygons_geojson.get("features", []):
            geom = feat.get("geometry")
            if geom:
                try:
                    flood_shapes.append(shape(geom))
                except Exception:
                    pass
    flood_union = unary_union(flood_shapes) if flood_shapes else None

    facilities: list[FacilityRecord] = []
    routes: list[RouteAssessment] = []
    pop_zones: list[dict[str, Any]] = []
    resources: list[dict[str, Any]] = []

    for idx, feat in enumerate(geojson_data.get("features", [])):
        props = feat.get("properties") or {}
        geom = feat.get("geometry") or {}
        ftype = props.get("feature_type", "")
        gtype = geom.get("type", "")

        if ftype == "facility" or (gtype == "Point" and props.get("facility_type")):
            lon, lat = geom["coordinates"][:2]
            dist = geodesic_distance_m(ref_lat, ref_lon, lat, lon) if ref_lat is not None and ref_lon is not None else None
            facilities.append(
                FacilityRecord(
                    id=str(props.get("id") or f"fac-{idx}"),
                    name=str(props.get("name") or f"Facility {idx}"),
                    facility_type=str(props.get("facility_type") or "facility"),
                    lat=float(lat),
                    lon=float(lon),
                    capacity=props.get("capacity"),
                    status=str(props.get("status") or "operational"),
                    distance_m=round(dist, 1) if dist is not None else None,
                    data_origin=origin,
                )
            )
        elif ftype == "road" or gtype == "LineString":
            coords = geom.get("coordinates", [])
            line = LineString(coords) if len(coords) >= 2 else None
            status = "accessible"
            reason = None
            if line is not None and flood_union is not None and not flood_union.is_empty:
                if line.intersects(flood_union):
                    inter_len = line.intersection(flood_union).length
                    ratio = inter_len / max(1e-9, line.length)
                    if ratio > 0.25:
                        status = "blocked"
                        reason = "Intersects estimated flood polygon"
                    else:
                        status = "partially_blocked"
                        reason = "Partially intersects estimated flood polygon"
            length_m = 0.0
            for i in range(len(coords) - 1):
                length_m += geodesic_distance_m(coords[i][1], coords[i][0], coords[i + 1][1], coords[i + 1][0])
            routes.append(
                RouteAssessment(
                    route_id=str(props.get("id") or f"road-{idx}"),
                    name=str(props.get("name") or f"Route {idx}"),
                    status=status,  # type: ignore[arg-type]
                    length_m=round(length_m, 1),
                    blocked_reason=reason,
                    coordinates=[[float(c[0]), float(c[1])] for c in coords],
                    data_origin=origin,
                )
            )
        elif ftype == "population_zone":
            pop_zones.append(
                {
                    "id": props.get("id", f"pop-{idx}"),
                    "name": props.get("name", f"Zone {idx}"),
                    "population_est": int(props.get("population_est", 0)),
                    "vulnerability": props.get("vulnerability", "unknown"),
                }
            )
        elif ftype == "resource":
            resources.append(
                {
                    "id": props.get("id", f"res-{idx}"),
                    "name": props.get("name", f"Resource {idx}"),
                    "resource_type": props.get("resource_type", "unit"),
                    "units": props.get("units", 1),
                    "status": props.get("status", "standby"),
                }
            )

    hospitals = [f for f in facilities if f.facility_type == "hospital"]
    shelters = [f for f in facilities if f.facility_type == "shelter"]
    nearest_hosp = min(hospitals, key=lambda f: f.distance_m if f.distance_m is not None else 1e12, default=None)
    nearest_shel = min(shelters, key=lambda f: f.distance_m if f.distance_m is not None else 1e12, default=None)
    total_pop = sum(z["population_est"] for z in pop_zones) if pop_zones else None

    blocked_n = sum(1 for r in routes if r.status == "blocked")
    acc_n = sum(1 for r in routes if r.status == "accessible")
    prefix = "SAMPLE GIS layers: " if using_sample else ""
    summary = f"{prefix}{len(facilities)} facilities, {acc_n} accessible route(s), {blocked_n} blocked route(s)."

    return GeospatialResult(
        using_sample_data=using_sample,
        data_origin=origin,
        facilities=facilities,
        routes=routes,
        population_zones=pop_zones,
        available_resources=resources,
        nearest_hospital=nearest_hosp,
        nearest_shelter=nearest_shel,
        affected_population_est=total_pop,
        summary=summary,
    )
