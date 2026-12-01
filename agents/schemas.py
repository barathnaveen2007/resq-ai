"""Shared Pydantic v2 data contracts for all RESQ AI lanes."""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field, model_validator


class DataOrigin(str, Enum):
    REAL = "real"
    SAMPLE = "sample"
    SIMULATED = "simulated"
    ESTIMATED = "estimated"
    FALLBACK = "fallback"


class CoordStatus(str, Enum):
    ESTIMATED = "estimated"
    VERIFIED = "verified"
    UNAVAILABLE = "unavailable"


class SeverityLevel(str, Enum):
    LOW = "Low"
    MODERATE = "Moderate"
    HIGH = "High"
    CRITICAL = "Critical"


class AgentMode(str, Enum):
    LLM = "llm"
    FALLBACK = "fallback"


class CameraIntrinsics(BaseModel):
    """Pinhole camera intrinsic parameters."""

    fx: float = Field(..., gt=0, description="Focal length X in pixels")
    fy: float = Field(..., gt=0, description="Focal length Y in pixels")
    cx: float = Field(..., ge=0, description="Principal point X in pixels")
    cy: float = Field(..., ge=0, description="Principal point Y in pixels")
    image_width: int = Field(..., gt=0)
    image_height: int = Field(..., gt=0)
    distortion_coeffs: list[float] = Field(default_factory=list)
    source: str = Field(default="explicit")


class UAVPose(BaseModel):
    """UAV GNSS and gimbal/camera orientation.

    Convention:
    - lat, lon: WGS84 decimal degrees
    - alt_m: Altitude above ground plane (AGL) in meters (> 0)
    - yaw_deg: Heading clockwise from True North (0=N, 90=E, 180=S, 270=W)
    - pitch_deg: Camera pitch from horizontal (-90=nadir straight down, 0=horizon)
    - roll_deg: Camera roll around optical axis in degrees (0=level)
    """

    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    alt_m: float = Field(..., gt=0.0, description="Altitude AGL in meters")
    alt_asl_m: Optional[float] = Field(default=None, description="Altitude ASL in meters")
    ground_elevation_m: float = Field(default=0.0)
    yaw_deg: float = Field(default=0.0)
    pitch_deg: float = Field(default=-90.0, ge=-90.0, le=90.0)
    roll_deg: float = Field(default=0.0, ge=-180.0, le=180.0)
    timestamp: Optional[str] = None


class FrameMetadata(BaseModel):
    """Extracted metadata for an image or video frame; missing fields remain None."""

    source_file: str
    frame_index: int = 0
    timestamp: Optional[str] = None
    lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    lon: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    alt_m: Optional[float] = Field(default=None, gt=0.0)
    gnss_altitude_m: Optional[float] = None
    altitude_reference: Literal["unknown", "AGL", "MSL", "ellipsoid"] = "AGL"
    ground_elevation_m: Optional[float] = None
    yaw_deg: Optional[float] = None
    pitch_deg: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    roll_deg: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    intrinsics: Optional[CameraIntrinsics] = None
    gnss_hdop_m: Optional[float] = Field(default=None, ge=0.0)
    gnss_hdop: Optional[float] = Field(default=None, ge=0.0)
    gnss_pdop: Optional[float] = Field(default=None, ge=0.0)
    gnss_vdop: Optional[float] = Field(default=None, ge=0.0)
    gnss_constellations: list[str] = Field(default_factory=list)
    gnss_fix_valid: Optional[bool] = None
    gnss_fix_quality: Optional[int] = Field(default=None, ge=0)
    gnss_fix_type: Optional[str] = None
    gnss_satellites_used: Optional[int] = Field(default=None, ge=0)
    gnss_satellites_in_view: Optional[int] = Field(default=None, ge=0)
    gnss_latitude_sigma_m: Optional[float] = Field(default=None, ge=0.0)
    gnss_longitude_sigma_m: Optional[float] = Field(default=None, ge=0.0)
    gnss_altitude_sigma_m: Optional[float] = Field(default=None, ge=0.0)
    gnss_horizontal_sigma_m: Optional[float] = Field(default=None, ge=0.0)
    gnss_horizontal_accuracy_m: Optional[float] = Field(default=None, ge=0.0)
    nmea_checksums: list[str] = Field(default_factory=list)
    nmea_checksum_status: Literal[
        "not_applicable", "verified", "not_present", "mixed", "contains_invalid"
    ] = "not_applicable"
    attitude_uncertainty_deg: Optional[float] = Field(default=None, ge=0.0)
    positioning_source: str = "unknown"
    receiver_model: Optional[str] = None
    metadata_source: str = "none"
    missing_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    def to_pose_if_complete(self) -> tuple[Optional[UAVPose], list[str]]:
        missing: list[str] = []
        requires_explicit_fix = "nmea" in self.metadata_source.lower().split("+")
        if self.gnss_fix_valid is False or (
            requires_explicit_fix and self.gnss_fix_valid is not True
        ):
            missing.append("valid_gnss_fix")
        if self.lat is None:
            missing.append("lat")
        if self.lon is None:
            missing.append("lon")
        altitude_agl = self.alt_m
        if (
            altitude_agl is None
            and self.gnss_altitude_m is not None
            and self.altitude_reference == "MSL"
            and self.ground_elevation_m is not None
        ):
            altitude_agl = self.gnss_altitude_m - self.ground_elevation_m
        if altitude_agl is None or altitude_agl <= 0:
            missing.append("alt_m")
        if self.yaw_deg is None:
            missing.append("yaw_deg")
        if self.pitch_deg is None:
            missing.append("pitch_deg")
        if self.roll_deg is None:
            missing.append("roll_deg")
        if self.intrinsics is None:
            missing.append("intrinsics")
        if missing:
            return None, missing
        return (
            UAVPose(
                lat=self.lat,
                lon=self.lon,
                alt_m=altitude_agl,
                alt_asl_m=(
                    self.gnss_altitude_m
                    if self.altitude_reference == "MSL"
                    else None
                ),
                ground_elevation_m=self.ground_elevation_m or 0.0,
                yaw_deg=self.yaw_deg,
                pitch_deg=self.pitch_deg,
                roll_deg=self.roll_deg,
                timestamp=self.timestamp,
            ),
            [],
        )


class DetectionRecord(BaseModel):
    """Single object detection with honest georeferencing status."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    source_file: str
    frame_index: int = Field(default=0, ge=0)
    timestamp: str
    timestamp_source: Literal["capture_time", "inference", "unknown"] = "unknown"
    class_name: str = Field(..., alias="class")
    confidence: float = Field(..., ge=0.0, le=1.0)
    bbox_xyxy: list[float] = Field(..., min_length=4, max_length=4)
    lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    lon: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    alt: Optional[float] = None
    coord_status: CoordStatus = CoordStatus.UNAVAILABLE
    coord_reason: str = ""
    est_error_m: Optional[float] = Field(default=None, ge=0.0)
    ground_truth_error_m: Optional[float] = Field(default=None, ge=0.0)
    positioning_source: str = "unknown"
    gnss_fix_valid: Optional[bool] = None
    gnss_fix_quality: Optional[int] = Field(default=None, ge=0)
    gnss_fix_type: Optional[str] = None
    gnss_altitude_m: Optional[float] = None
    altitude_reference: Literal["unknown", "AGL", "MSL", "ellipsoid"] = "unknown"
    gnss_constellations: list[str] = Field(default_factory=list)
    gnss_satellites_used: Optional[int] = Field(default=None, ge=0)
    gnss_satellites_in_view: Optional[int] = Field(default=None, ge=0)
    gnss_hdop: Optional[float] = Field(default=None, ge=0.0)
    gnss_horizontal_sigma_m: Optional[float] = Field(default=None, ge=0.0)
    gnss_horizontal_accuracy_m: Optional[float] = Field(default=None, ge=0.0)
    nmea_checksums: list[str] = Field(default_factory=list)
    nmea_checksum_status: Literal[
        "not_applicable", "verified", "not_present", "mixed", "contains_invalid"
    ] = "not_applicable"
    data_origin: DataOrigin = DataOrigin.REAL

    @model_validator(mode="after")
    def _validate_coord_integrity(self) -> "DetectionRecord":
        if self.coord_status == CoordStatus.UNAVAILABLE:
            if self.lat is not None or self.lon is not None:
                raise ValueError(
                    "Unavailable coordinates must keep lat and lon as None."
                )
            if not self.coord_reason.strip():
                raise ValueError(
                    "Unavailable coordinates must include a non-empty coord_reason."
                )
        else:
            if self.lat is None or self.lon is None:
                raise ValueError(
                    f"coord_status={self.coord_status.value} requires non-null lat and lon."
                )
        return self


class VisionSummary(BaseModel):
    """Output of the Vision inference stage."""

    total_frames_processed: int = Field(default=0, ge=0)
    inference_fps: float = Field(default=0.0, ge=0.0)
    avg_latency_ms: float = Field(default=0.0, ge=0.0)
    backend: str = "ultralytics"
    model_name: str = "yolov8n.pt"
    can_detect_aerial_buildings: bool = False
    capability_notice: str = (
        "Standard COCO model detects people and vehicles; aerial buildings require custom aerial weights."
    )
    counts_by_class: dict[str, int] = Field(default_factory=dict)
    annotated_media_path: Optional[str] = None
    onnx_model_path: Optional[str] = None
    detections: list[DetectionRecord] = Field(default_factory=list)
    data_origin: DataOrigin = DataOrigin.REAL
    warnings: list[str] = Field(default_factory=list)
    nmea_checksum_status: Literal[
        "not_applicable", "verified", "not_present", "mixed", "contains_invalid"
    ] = "not_applicable"


class GroundTruthPoint(BaseModel):
    """Ground truth survey point for georeferencing accuracy evaluation."""

    id: str
    target_detection_id: Optional[str] = None
    class_name: Optional[str] = Field(default=None, alias="class")
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    alt: Optional[float] = None
    label: Optional[str] = None

    model_config = ConfigDict(populate_by_name=True)


class GeorefEvaluationResult(BaseModel):
    """Measured accuracy against ground truth (never fabricated when absent)."""

    evaluated: bool = False
    matched_count: int = 0
    target_error_m: float = 10.0
    mean_error_m: Optional[float] = None
    median_error_m: Optional[float] = None
    rmse_m: Optional[float] = None
    max_error_m: Optional[float] = None
    pct_within_10m: Optional[float] = None
    meets_target: Optional[bool] = None
    per_point_errors: list[dict[str, Any]] = Field(default_factory=list)
    status_label: str = "Not evaluated"
    note: str = "No ground truth checkpoints provided."
    data_origin: DataOrigin = DataOrigin.REAL


class GnssSummary(BaseModel):
    """Receiver-reported positioning coverage for the mission."""

    positioning_source: str = "unknown"
    receiver_model: Optional[str] = None
    record_count: int = Field(default=0, ge=0)
    valid_fix_count: int = Field(default=0, ge=0)
    constellations: list[str] = Field(default_factory=list)
    first_timestamp: Optional[str] = None
    last_timestamp: Optional[str] = None
    max_satellites_used: Optional[int] = Field(default=None, ge=0)
    max_satellites_in_view: Optional[int] = Field(default=None, ge=0)
    median_hdop: Optional[float] = Field(default=None, ge=0.0)
    minimum_reported_horizontal_accuracy_m: Optional[float] = Field(default=None, ge=0.0)
    minimum_reported_horizontal_sigma_m: Optional[float] = Field(default=None, ge=0.0)
    last_reported_altitude_m: Optional[float] = None
    altitude_reference: Literal["unknown", "AGL", "MSL", "ellipsoid"] = "unknown"
    warnings: list[str] = Field(default_factory=list)
    nmea_checksum_status: Literal[
        "not_applicable", "verified", "not_present", "mixed", "contains_invalid"
    ] = "not_applicable"


class FloodAssessment(BaseModel):
    """Heuristic flood/water surface estimate."""

    flooded_area_pct: float = Field(default=0.0, ge=0.0, le=100.0)
    flooded_area_m2: Optional[float] = Field(default=None, ge=0.0)
    flood_polygons_geojson: Optional[dict[str, Any]] = None
    flood_overlay_path: Optional[str] = None
    method_name: str = "HSV + Visible Water Spectral Heuristic"
    limitations: str = (
        "RGB heuristic cannot see under dense canopy or cloud cover and may confuse dark shadows or wet asphalt with standing water."
    )
    data_origin: DataOrigin = DataOrigin.ESTIMATED


class ChangeDetectionResult(BaseModel):
    """Multi-temporal before/after image comparison."""

    available: bool = False
    pre_timestamp: Optional[str] = None
    post_timestamp: Optional[str] = None
    changed_area_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    diff_image_path: Optional[str] = None
    summary: str = "Not available (single timestamp provided)."
    data_origin: DataOrigin = DataOrigin.ESTIMATED


class SeverityFactor(BaseModel):
    """Single row in the transparent weighted severity evidence table."""

    factor_id: str
    factor: str
    raw_value: str
    normalized_score: float = Field(..., ge=0.0, le=100.0)
    weight: float = Field(..., ge=0.0, le=1.0)
    contribution: float = Field(..., ge=0.0, le=100.0)
    notes: str = ""


class DamageAssessmentResult(BaseModel):
    """Aggregated disaster severity and hazard impact assessment."""

    severity_score: float = Field(..., ge=0.0, le=100.0)
    severity_level: SeverityLevel
    affected_buildings_count: int = Field(default=0, ge=0)
    people_in_hazard_count: int = Field(default=0, ge=0)
    vehicles_in_hazard_count: int = Field(default=0, ge=0)
    hazard_detection_ids: list[str] = Field(default_factory=list)
    flood_assessment: Optional[FloodAssessment] = None
    change_detection: Optional[ChangeDetectionResult] = None
    evidence_table: list[SeverityFactor] = Field(default_factory=list)
    summary: str = ""
    data_origin: DataOrigin = DataOrigin.ESTIMATED


class FacilityRecord(BaseModel):
    """Critical facility or shelter from GeoJSON."""

    id: str
    name: str
    facility_type: str
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    capacity: Optional[int] = Field(default=None, ge=0)
    status: str = "operational"
    distance_m: Optional[float] = Field(default=None, ge=0.0)
    data_origin: DataOrigin = DataOrigin.SAMPLE


class RouteAssessment(BaseModel):
    """Road segment accessibility vs flooded/affected zones."""

    route_id: str
    name: str
    status: Literal["accessible", "partially_blocked", "blocked"]
    length_m: Optional[float] = Field(default=None, ge=0.0)
    blocked_reason: Optional[str] = None
    coordinates: list[list[float]] = Field(
        default_factory=list, description="List of [lon, lat] coordinates"
    )
    data_origin: DataOrigin = DataOrigin.SAMPLE


class GeospatialResult(BaseModel):
    """Combined geospatial intelligence output."""

    using_sample_data: bool = True
    data_origin: DataOrigin = DataOrigin.SAMPLE
    facilities: list[FacilityRecord] = Field(default_factory=list)
    routes: list[RouteAssessment] = Field(default_factory=list)
    population_zones: list[dict[str, Any]] = Field(default_factory=list)
    available_resources: list[dict[str, Any]] = Field(default_factory=list)
    nearest_hospital: Optional[FacilityRecord] = None
    nearest_shelter: Optional[FacilityRecord] = None
    affected_population_est: Optional[int] = Field(default=None, ge=0)
    summary: str = ""


class AgentTraceEntry(BaseModel):
    """Audit trace for one specialist agent invocation."""

    agent_name: str
    mode: AgentMode
    mode_label: str
    status: Literal["success", "fallback", "error"]
    duration_ms: float = Field(default=0.0, ge=0.0)
    summary: str
    evidence_ids: list[str] = Field(default_factory=list)
    error_detail: Optional[str] = None


class PriorityTarget(BaseModel):
    """Prioritized location or area requiring attention."""

    id: str
    title: str
    priority: SeverityLevel
    lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    lon: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    coord_status: CoordStatus = CoordStatus.UNAVAILABLE
    category: Literal[
        "rescue", "stranded_person", "access_route", "facility", "inspection"
    ]
    evidence_ids: list[str] = Field(default_factory=list)
    reason: str


class EmergencyRecommendation(BaseModel):
    """Explainable emergency action recommendation requiring human approval."""

    id: str
    priority: SeverityLevel
    title: str
    target_lat: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    target_lon: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    supporting_evidence: list[str] = Field(default_factory=list)
    reason: str
    suggested_action: str
    resources_suggested: list[str] = Field(default_factory=list)
    limitations: str
    notice: str = "Recommendation only, human decision required"
    human_approval: Literal["pending", "approved", "rejected"] = "pending"
    approved_by_note: Optional[str] = None


class EmergencyPlanResult(BaseModel):
    """Output from the multi-agent orchestrator."""

    recommendations: list[EmergencyRecommendation] = Field(default_factory=list)
    priority_targets: list[PriorityTarget] = Field(default_factory=list)
    inspection_areas: list[str] = Field(default_factory=list)
    ai_mode_summary: str = "Rule-based fallback (not an autonomous AI agent)"
    trace_log: list[AgentTraceEntry] = Field(default_factory=list)
    executive_summary: str = ""
    data_origin: DataOrigin = DataOrigin.FALLBACK


class MissionReport(BaseModel):
    """Top-level integrated report passed to UI and exporters."""

    mission_id: str
    mission_name: str
    generated_at: str
    data_origin: DataOrigin
    using_sample_data: bool = False
    vision: VisionSummary
    georef_eval: GeorefEvaluationResult
    gnss_summary: Optional[GnssSummary] = None
    damage: DamageAssessmentResult
    geospatial: GeospatialResult
    emergency_plan: EmergencyPlanResult
