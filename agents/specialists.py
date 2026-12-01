"""Six specialized Pydantic agents with Groq LLM + deterministic rule-based fallback."""

from __future__ import annotations

import time
from typing import Any, Optional

from pydantic import BaseModel, Field

from agents.groq_client import GroqReasoningClient
from agents.schemas import (
    AgentMode,
    AgentTraceEntry,
    CoordStatus,
    DamageAssessmentResult,
    DataOrigin,
    EmergencyPlanResult,
    EmergencyRecommendation,
    GeorefEvaluationResult,
    GeospatialResult,
    PriorityTarget,
    SeverityLevel,
    VisionSummary,
)

FALLBACK_LABEL = "Rule-based fallback (not an autonomous AI agent)"
_REGIONAL_CONTEXT = (
    "Operational context: India, with this pilot focused on Tamil Nadu. Use metric units "
    "and Indian English. Refer to a Tamil Nadu district or local service only when supported "
    "by supplied coordinates or data; never invent local contacts, facilities, policies, "
    "weather, road conditions, or emergency procedures. Treat NavIC as a GNSS constellation "
    "only when supplied telemetry explicitly reports it. Do not claim live receiver access, "
    "improved accuracy, or a NavIC fix unless the active stream or supplied telemetry supports it. "
    "Use only supplied coordinates and GNSS "
    "quality metadata."
)


class _AgentNarrative(BaseModel):
    summary: str
    evidence_ids: list[str] = Field(default_factory=list)


class _ResponsePlanLLM(BaseModel):
    executive_summary: str
    recommendations: list[EmergencyRecommendation] = Field(default_factory=list)
    inspection_areas: list[str] = Field(default_factory=list)


def _run_llm_or_fallback(
    agent_name: str,
    use_llm: bool,
    client: GroqReasoningClient,
    system_prompt: str,
    payload: dict[str, Any],
    fallback_fn,
    response_model: type[BaseModel] = _AgentNarrative,
) -> tuple[Any, AgentTraceEntry]:
    t0 = time.perf_counter()
    if use_llm and client.is_available():
        res, err = client.structured_reason(
            f"{_REGIONAL_CONTEXT}\n\n{system_prompt}", payload, response_model
        )
        if res is not None:
            dur = round((time.perf_counter() - t0) * 1000.0, 2)
            ev = getattr(res, "evidence_ids", [])
            summ = getattr(res, "summary", getattr(res, "executive_summary", "LLM completed"))
            return res, AgentTraceEntry(
                agent_name=agent_name,
                mode=AgentMode.LLM,
                mode_label=f"Groq LLM ({client.model})",
                status="success",
                duration_ms=dur,
                summary=summ,
                evidence_ids=ev,
            )
        fb = fallback_fn()
        dur = round((time.perf_counter() - t0) * 1000.0, 2)
        return fb, AgentTraceEntry(
            agent_name=agent_name,
            mode=AgentMode.FALLBACK,
            mode_label=FALLBACK_LABEL,
            status="fallback",
            duration_ms=dur,
            summary=getattr(fb, "summary", getattr(fb, "executive_summary", "Fallback completed")),
            evidence_ids=getattr(fb, "evidence_ids", []),
            error_detail=err,
        )

    fb = fallback_fn()
    dur = round((time.perf_counter() - t0) * 1000.0, 2)
    return fb, AgentTraceEntry(
        agent_name=agent_name,
        mode=AgentMode.FALLBACK,
        mode_label=FALLBACK_LABEL,
        status="fallback",
        duration_ms=dur,
        summary=getattr(fb, "summary", getattr(fb, "executive_summary", "Fallback completed")),
        evidence_ids=getattr(fb, "evidence_ids", []),
    )


def run_vision_agent(vision: VisionSummary, use_llm: bool, client: GroqReasoningClient) -> tuple[_AgentNarrative, AgentTraceEntry]:
    ev_ids = [d.id for d in vision.detections[:10]]
    def _fb() -> _AgentNarrative:
        return _AgentNarrative(
            summary=(
                f"Processed {vision.total_frames_processed} frame(s) at {vision.inference_fps:.1f} FPS "
                f"({vision.counts_by_class}). {vision.capability_notice}"
            ),
            evidence_ids=ev_ids,
        )
    return _run_llm_or_fallback(
        "Vision Agent",
        use_llm,
        client,
        "Summarize disaster vision detections strictly from JSON. Cite only provided evidence_ids. Return JSON {summary, evidence_ids}.",
        {"counts": vision.counts_by_class, "fps": vision.inference_fps, "notice": vision.capability_notice, "evidence_ids": ev_ids},
        _fb,
    )


def run_geolocation_agent(
    vision: VisionSummary, georef_eval: GeorefEvaluationResult, use_llm: bool, client: GroqReasoningClient
) -> tuple[_AgentNarrative, AgentTraceEntry]:
    geo_ids = [d.id for d in vision.detections if d.coord_status != CoordStatus.UNAVAILABLE][:10]
    unavail_n = sum(1 for d in vision.detections if d.coord_status == CoordStatus.UNAVAILABLE)
    def _fb() -> _AgentNarrative:
        eval_txt = (
            f"Mean error {georef_eval.mean_error_m:.2f}m (<=10m target: {georef_eval.meets_target})."
            if georef_eval.evaluated and georef_eval.mean_error_m is not None
            else georef_eval.status_label
        )
        return _AgentNarrative(
            summary=f"{len(geo_ids)} georeferenced, {unavail_n} unavailable. Accuracy: {eval_txt}",
            evidence_ids=geo_ids,
        )
    return _run_llm_or_fallback(
        "Geolocation Agent",
        use_llm,
        client,
        "Summarize georeferencing coverage and accuracy strictly from JSON. Cite only provided evidence_ids. Return JSON {summary, evidence_ids}.",
        {"georeferenced_ids": geo_ids, "unavailable_count": unavail_n, "eval": georef_eval.model_dump(mode="json")},
        _fb,
    )


def run_damage_agent(damage: DamageAssessmentResult, use_llm: bool, client: GroqReasoningClient) -> tuple[_AgentNarrative, AgentTraceEntry]:
    ev_ids = list(damage.hazard_detection_ids[:10])
    def _fb() -> _AgentNarrative:
        return _AgentNarrative(summary=damage.summary, evidence_ids=ev_ids)
    return _run_llm_or_fallback(
        "Damage Assessment Agent",
        use_llm,
        client,
        "Summarize disaster damage severity and evidence table strictly from JSON. Cite only provided evidence_ids. Return JSON {summary, evidence_ids}.",
        {"severity_score": damage.severity_score, "severity_level": damage.severity_level.value, "evidence_ids": ev_ids},
        _fb,
    )


def run_spatial_agent(geospatial: GeospatialResult, use_llm: bool, client: GroqReasoningClient) -> tuple[_AgentNarrative, AgentTraceEntry]:
    ev_ids = [r.route_id for r in geospatial.routes] + [f.id for f in geospatial.facilities[:5]]
    def _fb() -> _AgentNarrative:
        return _AgentNarrative(summary=geospatial.summary, evidence_ids=ev_ids)
    return _run_llm_or_fallback(
        "Geospatial Intelligence Agent",
        use_llm,
        client,
        "Summarize facility proximity and road accessibility strictly from JSON. Cite only provided evidence_ids. Return JSON {summary, evidence_ids}.",
        {"summary": geospatial.summary, "evidence_ids": ev_ids},
        _fb,
    )


def run_response_agent(
    vision: VisionSummary,
    damage: DamageAssessmentResult,
    geospatial: GeospatialResult,
    use_llm: bool,
    client: GroqReasoningClient,
) -> tuple[_ResponsePlanLLM, AgentTraceEntry, list[PriorityTarget]]:
    geo_people = [d for d in vision.detections if d.class_name == "person" and d.coord_status != CoordStatus.UNAVAILABLE]
    geo_vehicles = [d for d in vision.detections if d.class_name == "vehicle" and d.coord_status != CoordStatus.UNAVAILABLE]
    unavail = [d for d in vision.detections if d.coord_status == CoordStatus.UNAVAILABLE]

    targets: list[PriorityTarget] = []
    for p in geo_people[:3]:
        targets.append(
            PriorityTarget(
                id=f"pt-{p.id}",
                title=f"Possible Stranded Person ({p.id})",
                priority=SeverityLevel.CRITICAL if damage.severity_level in (SeverityLevel.HIGH, SeverityLevel.CRITICAL) else SeverityLevel.HIGH,
                lat=p.lat,
                lon=p.lon,
                coord_status=p.coord_status,
                category="stranded_person",
                evidence_ids=[p.id],
                reason="Person detected in disaster assessment zone.",
            )
        )
    for v in geo_vehicles[:2]:
        targets.append(
            PriorityTarget(
                id=f"pt-{v.id}",
                title=f"Vehicle in Hazard Area ({v.id})",
                priority=SeverityLevel.HIGH,
                lat=v.lat,
                lon=v.lon,
                coord_status=v.coord_status,
                category="rescue",
                evidence_ids=[v.id],
                reason="Vehicle detected in assessed scene.",
            )
        )

    def _fb() -> _ResponsePlanLLM:
        recs: list[EmergencyRecommendation] = []
        if geo_people:
            p0 = geo_people[0]
            acc_routes = [r.name for r in geospatial.routes if r.status == "accessible"]
            route_hint = acc_routes[0] if acc_routes else "nearest verified clear corridor"
            res_hint = [r["name"] for r in geospatial.available_resources[:1]] or ["Search & Rescue Team"]
            recs.append(
                EmergencyRecommendation(
                    id="rec-01",
                    priority=SeverityLevel.CRITICAL,
                    title=f"Prioritize Rescue Check for Person ({p0.id})",
                    target_lat=p0.lat,
                    target_lon=p0.lon,
                    supporting_evidence=[p0.id] + [r.route_id for r in geospatial.routes[:1]],
                    reason=f"Georeferenced person detection in {damage.severity_level.value} severity zone.",
                    suggested_action=f"Stage rescue team via {route_hint} and verify visual contact.",
                    resources_suggested=res_hint,
                    limitations="Coordinates are photogrammetric estimates; verify on-site.",
                )
            )
        if geo_vehicles or geospatial.nearest_hospital:
            v0 = geo_vehicles[0] if geo_vehicles else None
            hosp = geospatial.nearest_hospital
            recs.append(
                EmergencyRecommendation(
                    id="rec-02",
                    priority=SeverityLevel.HIGH,
                    title="Establish Medical Staging & Route Clearance",
                    target_lat=v0.lat if v0 else (hosp.lat if hosp else None),
                    target_lon=v0.lon if v0 else (hosp.lon if hosp else None),
                    supporting_evidence=([v0.id] if v0 else []) + ([hosp.id] if hosp else []),
                    reason="Coordinate casualty transport and inspect blocked/partially blocked roads.",
                    suggested_action=(
                        f"Route medical support toward {hosp.name}." if hosp else "Assign medical unit to staging perimeter."
                    ),
                    resources_suggested=[r["name"] for r in geospatial.available_resources[1:2]] or ["Medical Unit"],
                    limitations="Road accessibility derived from heuristic flood overlay.",
                )
            )
        if not recs:
            recs.append(
                EmergencyRecommendation(
                    id="rec-01",
                    priority=damage.severity_level,
                    title="Conduct Targeted Aerial Reconnaissance",
                    supporting_evidence=[d.id for d in vision.detections[:3]] or ["assessment-summary"],
                    reason="No georeferenced people/vehicles confirmed; further reconnaissance needed.",
                    suggested_action="Re-fly sector with complete GNSS/attitude telemetry enabled.",
                    resources_suggested=["UAV Recon Unit"],
                    limitations="Unavailable or sparse georeferenced detections.",
                )
            )
        insp = [f"Detection {d.id} ({d.class_name}): {d.coord_reason}" for d in unavail[:5]]
        return _ResponsePlanLLM(
            executive_summary=(
                f"{damage.severity_level.value} severity ({damage.severity_score:.1f}/100). "
                f"{len(recs)} recommendation(s) generated for human review."
            ),
            recommendations=recs,
            inspection_areas=insp,
        )

    plan, trace = _run_llm_or_fallback(
        "Emergency Response Agent",
        use_llm,
        client,
        (
            "Generate explainable emergency recommendations strictly from JSON. "
            "Never auto-dispatch; set notice='Recommendation only, human decision required'. "
            "Cite only provided evidence IDs. Return JSON matching _ResponsePlanLLM."
        ),
        {
            "severity": damage.severity_level.value,
            "score": damage.severity_score,
            "people_ids": [p.id for p in geo_people],
            "vehicle_ids": [v.id for v in geo_vehicles],
            "routes": [r.model_dump(mode="json") for r in geospatial.routes],
            "resources": geospatial.available_resources,
        },
        _fb,
        response_model=_ResponsePlanLLM,
    )
    return plan, trace, targets


def run_report_agent(
    exec_summary: str, use_llm: bool, client: GroqReasoningClient
) -> tuple[_AgentNarrative, AgentTraceEntry]:
    def _fb() -> _AgentNarrative:
        return _AgentNarrative(summary=exec_summary, evidence_ids=[])
    return _run_llm_or_fallback(
        "Report Generation Agent",
        use_llm,
        client,
        "Polish executive situation summary strictly from JSON. Return JSON {summary, evidence_ids}.",
        {"executive_summary": exec_summary},
        _fb,
    )
