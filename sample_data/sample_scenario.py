"""Deterministic SAMPLE scenario data for Lane E UI previews and offline E2E fallback."""

from __future__ import annotations

from agents.schemas import (
    AgentMode,
    AgentTraceEntry,
    ChangeDetectionResult,
    CoordStatus,
    DamageAssessmentResult,
    DataOrigin,
    DetectionRecord,
    EmergencyPlanResult,
    EmergencyRecommendation,
    FacilityRecord,
    FloodAssessment,
    GeorefEvaluationResult,
    GeospatialResult,
    MissionReport,
    PriorityTarget,
    RouteAssessment,
    SeverityFactor,
    SeverityLevel,
    VisionSummary,
)


def build_sample_mission_report() -> MissionReport:
    """Return a clearly labelled SAMPLE MissionReport for UI development & demo."""
    detections = [
        DetectionRecord(
            id="smp-det-01",
            source_file="sample_post_flood.jpg",
            frame_index=0,
            timestamp="2026-12-01T08:15:00Z",
            **{"class": "person"},
            confidence=0.89,
            bbox_xyxy=[625.0, 328.0, 656.0, 388.0],
            lat=13.01100,
            lon=80.24200,
            alt=100.0,
            coord_status=CoordStatus.ESTIMATED,
            coord_reason="Ray-plane intersection from SAMPLE UAV pose & intrinsics",
            est_error_m=2.1,
            data_origin=DataOrigin.SAMPLE,
        ),
        DetectionRecord(
            id="smp-det-02",
            source_file="sample_post_flood.jpg",
            frame_index=0,
            timestamp="2026-12-01T08:15:00Z",
            **{"class": "vehicle"},
            confidence=0.84,
            bbox_xyxy=[858.0, 388.0, 946.0, 438.0],
            lat=13.01087,
            lon=80.24224,
            alt=100.0,
            coord_status=CoordStatus.ESTIMATED,
            coord_reason="Ray-plane intersection from SAMPLE UAV pose & intrinsics",
            est_error_m=2.4,
            data_origin=DataOrigin.SAMPLE,
        ),
        DetectionRecord(
            id="smp-det-03",
            source_file="sample_untagged_frame.jpg",
            frame_index=1,
            timestamp="2026-12-01T08:15:05Z",
            **{"class": "person"},
            confidence=0.76,
            bbox_xyxy=[410.0, 290.0, 442.0, 348.0],
            lat=None,
            lon=None,
            alt=None,
            coord_status=CoordStatus.UNAVAILABLE,
            coord_reason="Missing UAV GNSS and gimbal orientation metadata",
            est_error_m=None,
            data_origin=DataOrigin.SAMPLE,
        ),
    ]

    vision = VisionSummary(
        total_frames_processed=1,
        inference_fps=28.4,
        avg_latency_ms=35.2,
        backend="sample",
        model_name="yolov8n.pt (SAMPLE preview)",
        can_detect_aerial_buildings=False,
        capability_notice=(
            "Standard COCO model detects people and vehicles; aerial buildings require custom aerial weights."
        ),
        counts_by_class={"person": 2, "vehicle": 1, "building": 0},
        detections=detections,
        data_origin=DataOrigin.SAMPLE,
    )

    georef_eval = GeorefEvaluationResult(
        evaluated=True,
        matched_count=2,
        target_error_m=10.0,
        mean_error_m=2.7,
        median_error_m=2.7,
        rmse_m=2.8,
        max_error_m=3.1,
        pct_within_10m=100.0,
        meets_target=True,
        per_point_errors=[
            {"gt_id": "gt-1", "det_id": "smp-det-01", "error_m": 3.1},
            {"gt_id": "gt-2", "det_id": "smp-det-02", "error_m": 2.3},
        ],
        status_label="Measured against SAMPLE ground truth",
        note="Evaluated on 2 SAMPLE checkpoints.",
        data_origin=DataOrigin.SAMPLE,
    )

    flood = FloodAssessment(
        flooded_area_pct=44.5,
        flooded_area_m2=8920.0,
        flood_polygons_geojson={
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"id": "flood-zone-1", "data_origin": "sample"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [80.2405, 13.0102],
                                [80.2442, 13.0102],
                                [80.2442, 13.0119],
                                [80.2405, 13.0119],
                                [80.2405, 13.0102],
                            ]
                        ],
                    },
                }
            ],
        },
        data_origin=DataOrigin.SAMPLE,
    )

    change = ChangeDetectionResult(
        available=True,
        pre_timestamp="2026-11-30T08:00:00Z",
        post_timestamp="2026-12-01T08:15:00Z",
        changed_area_pct=41.2,
        summary="41.2% pixel/structural surface change between SAMPLE pre-disaster and post-flood frames.",
        data_origin=DataOrigin.SAMPLE,
    )

    factors = [
        SeverityFactor(
            factor_id="flood_coverage",
            factor="Estimated Flood Extent",
            raw_value="44.5%",
            normalized_score=66.8,
            weight=0.30,
            contribution=20.0,
            notes="HSV water heuristic (ESTIMATED)",
        ),
        SeverityFactor(
            factor_id="people_in_hazard",
            factor="People in Hazard Zone",
            raw_value="2 detected (1 georef in flood)",
            normalized_score=80.0,
            weight=0.30,
            contribution=24.0,
            notes="Includes stranded rooftop sighting",
        ),
        SeverityFactor(
            factor_id="vehicles_in_hazard",
            factor="Vehicles in Hazard Zone",
            raw_value="1",
            normalized_score=40.0,
            weight=0.15,
            contribution=6.0,
            notes="Partially submerged vehicle",
        ),
        SeverityFactor(
            factor_id="buildings_affected",
            factor="Affected Buildings",
            raw_value="0 (COCO model)",
            normalized_score=0.0,
            weight=0.15,
            contribution=0.0,
            notes="No aerial building weights active",
        ),
        SeverityFactor(
            factor_id="temporal_change",
            factor="Pre/Post Surface Change",
            raw_value="41.2%",
            normalized_score=68.0,
            weight=0.10,
            contribution=6.8,
            notes="Two-timestamp change ratio",
        ),
    ]

    damage = DamageAssessmentResult(
        severity_score=56.8,
        severity_level=SeverityLevel.HIGH,
        affected_buildings_count=0,
        people_in_hazard_count=2,
        vehicles_in_hazard_count=1,
        hazard_detection_ids=["smp-det-01", "smp-det-02"],
        flood_assessment=flood,
        change_detection=change,
        evidence_table=factors,
        summary="HIGH severity (56.8/100) driven by 44.5% estimated flood coverage and stranded person detection.",
        data_origin=DataOrigin.SAMPLE,
    )

    hosp = FacilityRecord(
        id="fac-hosp-1",
        name="Adyar Coastal General Hospital (SAMPLE)",
        facility_type="hospital",
        lat=13.0145,
        lon=80.2485,
        capacity=240,
        status="operational",
        distance_m=805.0,
        data_origin=DataOrigin.SAMPLE,
    )
    shel = FacilityRecord(
        id="fac-shel-1",
        name="Kotturpuram Relief Shelter (SAMPLE)",
        facility_type="shelter",
        lat=13.0168,
        lon=80.2412,
        capacity=450,
        status="operational",
        distance_m=651.0,
        data_origin=DataOrigin.SAMPLE,
    )

    geospatial = GeospatialResult(
        using_sample_data=True,
        data_origin=DataOrigin.SAMPLE,
        facilities=[
            hosp,
            shel,
            FacilityRecord(
                id="fac-infra-1",
                name="Adyar 110kV Substation (SAMPLE)",
                facility_type="critical_infra",
                lat=13.0102,
                lon=80.2430,
                status="at_risk",
                distance_m=140.0,
                data_origin=DataOrigin.SAMPLE,
            ),
        ],
        routes=[
            RouteAssessment(
                route_id="road-1",
                name="Riverbank Causeway Road (SAMPLE)",
                status="blocked",
                length_m=975.0,
                blocked_reason="Intersects estimated flood polygon",
                coordinates=[
                    [80.2385, 13.0110],
                    [80.2415, 13.0110],
                    [80.2445, 13.0110],
                    [80.2475, 13.0110],
                ],
                data_origin=DataOrigin.SAMPLE,
            ),
            RouteAssessment(
                route_id="road-2",
                name="Northern Elevated Bypass (SAMPLE)",
                status="accessible",
                length_m=1460.0,
                coordinates=[
                    [80.2350, 13.0155],
                    [80.2412, 13.0160],
                    [80.2485, 13.0145],
                ],
                data_origin=DataOrigin.SAMPLE,
            ),
        ],
        population_zones=[
            {
                "id": "pop-1",
                "name": "Low-Lying Riverbank Ward 14 (SAMPLE)",
                "population_est": 1850,
                "vulnerability": "high",
            }
        ],
        available_resources=[
            {
                "id": "res-boat-1",
                "name": "NDRF Inflatable Boat Unit A (SAMPLE)",
                "resource_type": "rescue_boat",
                "units": 3,
                "status": "standby",
            }
        ],
        nearest_hospital=hosp,
        nearest_shelter=shel,
        affected_population_est=1850,
        summary="SAMPLE GIS layers indicate Riverbank Causeway Road is blocked; Northern Elevated Bypass remains accessible.",
    )

    plan = EmergencyPlanResult(
        recommendations=[
            EmergencyRecommendation(
                id="rec-01",
                priority=SeverityLevel.CRITICAL,
                title="Dispatch Inflatable Boat Rescue to Stranded Person (SAMPLE)",
                target_lat=13.01100,
                target_lon=80.24200,
                supporting_evidence=["smp-det-01", "flood-zone-1", "road-1"],
                reason="Person detected inside estimated 44.5% flood zone with primary causeway road blocked.",
                suggested_action="Deploy NDRF Inflatable Boat Unit A via Northern Elevated Bypass staging point.",
                resources_suggested=["NDRF Inflatable Boat Unit A (SAMPLE)"],
                limitations="Based on SAMPLE imagery and RGB flood heuristic; verify water depth before boat launch.",
            ),
            EmergencyRecommendation(
                id="rec-02",
                priority=SeverityLevel.HIGH,
                title="Inspect Submerged Vehicle & Substation Perimeter (SAMPLE)",
                target_lat=13.01087,
                target_lon=80.24224,
                supporting_evidence=["smp-det-02", "fac-infra-1"],
                reason="Partially submerged vehicle near Adyar 110kV Substation poses electrical & entrapment risk.",
                suggested_action="Coordinate utility shutoff check before approaching flooded vehicle.",
                resources_suggested=["Mobile Medical & Ambulance Team B (SAMPLE)"],
                limitations="Coordinate accuracy estimated (+/- 2.4m theoretical); confirm power isolation on site.",
            ),
        ],
        priority_targets=[
            PriorityTarget(
                id="pt-1",
                title="Stranded Person — Ward 14",
                priority=SeverityLevel.CRITICAL,
                lat=13.01100,
                lon=80.24200,
                coord_status=CoordStatus.ESTIMATED,
                category="stranded_person",
                evidence_ids=["smp-det-01"],
                reason="Isolated detection surrounded by flood heuristic mask.",
            ),
            PriorityTarget(
                id="pt-2",
                title="Blocked Causeway Assessment",
                priority=SeverityLevel.HIGH,
                lat=13.01087,
                lon=80.24224,
                coord_status=CoordStatus.ESTIMATED,
                category="access_route",
                evidence_ids=["smp-det-02", "road-1"],
                reason="Primary access road intersects flood zone.",
            ),
        ],
        inspection_areas=[
            "Untagged detection smp-det-03 (coordinates unavailable due to missing GNSS)",
            "Adyar 110kV Substation perimeter",
        ],
        ai_mode_summary="Rule-based fallback (not an autonomous AI agent)",
        trace_log=[
            AgentTraceEntry(
                agent_name="Vision Agent",
                mode=AgentMode.FALLBACK,
                mode_label="Rule-based fallback (not an autonomous AI agent)",
                status="fallback",
                duration_ms=2.1,
                summary="2 persons, 1 vehicle detected (SAMPLE).",
                evidence_ids=["smp-det-01", "smp-det-02", "smp-det-03"],
            ),
            AgentTraceEntry(
                agent_name="Geolocation Agent",
                mode=AgentMode.FALLBACK,
                mode_label="Rule-based fallback (not an autonomous AI agent)",
                status="fallback",
                duration_ms=1.8,
                summary="2/3 georeferenced; mean error 2.7m <= 10m target (SAMPLE).",
                evidence_ids=["smp-det-01", "smp-det-02"],
            ),
            AgentTraceEntry(
                agent_name="Damage Assessment Agent",
                mode=AgentMode.FALLBACK,
                mode_label="Rule-based fallback (not an autonomous AI agent)",
                status="fallback",
                duration_ms=1.5,
                summary="HIGH severity (56.8/100); 44.5% flood extent.",
                evidence_ids=["flood-zone-1"],
            ),
            AgentTraceEntry(
                agent_name="Geospatial Intelligence Agent",
                mode=AgentMode.FALLBACK,
                mode_label="Rule-based fallback (not an autonomous AI agent)",
                status="fallback",
                duration_ms=1.9,
                summary="1 road blocked, Northern Bypass accessible; nearest shelter 651m.",
                evidence_ids=["road-1", "road-2", "fac-shel-1"],
            ),
            AgentTraceEntry(
                agent_name="Emergency Response Agent",
                mode=AgentMode.FALLBACK,
                mode_label="Rule-based fallback (not an autonomous AI agent)",
                status="fallback",
                duration_ms=2.4,
                summary="Generated 2 human-approval recommendations.",
                evidence_ids=["rec-01", "rec-02"],
            ),
            AgentTraceEntry(
                agent_name="Report Generation Agent",
                mode=AgentMode.FALLBACK,
                mode_label="Rule-based fallback (not an autonomous AI agent)",
                status="fallback",
                duration_ms=1.2,
                summary="Compiled SAMPLE mission report.",
                evidence_ids=["rec-01", "rec-02"],
            ),
        ],
        executive_summary=(
            "SAMPLE Scenario: High flood severity (56.8/100) in Ward 14 with 1 georeferenced stranded person "
            "and 1 blocked arterial road. Use Northern Elevated Bypass for staging; human approval required."
        ),
        data_origin=DataOrigin.SAMPLE,
    )

    return MissionReport(
        mission_id="RESQ-SAMPLE-001",
        mission_name="Adyar Coastal Flood Assessment (SAMPLE)",
        generated_at="2026-12-01T08:16:00Z",
        data_origin=DataOrigin.SAMPLE,
        using_sample_data=True,
        vision=vision,
        georef_eval=georef_eval,
        damage=damage,
        geospatial=geospatial,
        emergency_plan=plan,
    )
