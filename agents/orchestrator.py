"""Multi-agent orchestrator coordinating all 6 specialist agents."""

from __future__ import annotations

from agents.groq_client import GroqReasoningClient
from agents.schemas import (
    AgentMode,
    DamageAssessmentResult,
    DataOrigin,
    EmergencyPlanResult,
    GeorefEvaluationResult,
    GeospatialResult,
    VisionSummary,
)
from agents.specialists import (
    FALLBACK_LABEL,
    run_damage_agent,
    run_geolocation_agent,
    run_report_agent,
    run_response_agent,
    run_spatial_agent,
    run_vision_agent,
)


class AgentOrchestrator:
    """Runs the 6-agent pipeline and records a full audit trace."""

    def __init__(
        self, use_llm: bool = True, groq_client: GroqReasoningClient | None = None
    ) -> None:
        self.use_llm = use_llm
        self.client = groq_client or GroqReasoningClient()

    def run(
        self,
        vision: VisionSummary,
        georef_eval: GeorefEvaluationResult,
        damage: DamageAssessmentResult,
        geospatial: GeospatialResult,
    ) -> EmergencyPlanResult:
        _, t1 = run_vision_agent(vision, self.use_llm, self.client)
        _, t2 = run_geolocation_agent(vision, georef_eval, self.use_llm, self.client)
        _, t3 = run_damage_agent(damage, self.use_llm, self.client)
        _, t4 = run_spatial_agent(geospatial, self.use_llm, self.client)
        plan_llm, t5, targets = run_response_agent(
            vision, damage, geospatial, self.use_llm, self.client
        )
        rep_narr, t6 = run_report_agent(plan_llm.executive_summary, self.use_llm, self.client)

        trace = [t1, t2, t3, t4, t5, t6]
        llm_count = sum(1 for t in trace if t.mode == AgentMode.LLM)
        if llm_count == len(trace):
            ai_summary = f"Groq LLM Active ({self.client.model})"
            origin = DataOrigin.REAL
        elif llm_count > 0:
            ai_summary = f"Hybrid: {llm_count}/6 Groq LLM, {len(trace) - llm_count}/6 {FALLBACK_LABEL}"
            origin = DataOrigin.FALLBACK
        else:
            ai_summary = FALLBACK_LABEL
            origin = DataOrigin.FALLBACK

        return EmergencyPlanResult(
            recommendations=plan_llm.recommendations,
            priority_targets=targets,
            inspection_areas=plan_llm.inspection_areas,
            ai_mode_summary=ai_summary,
            trace_log=trace,
            executive_summary=rep_narr.summary,
            data_origin=origin,
        )
