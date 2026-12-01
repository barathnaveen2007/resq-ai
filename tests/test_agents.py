"""Unit tests for Lane D 6-agent orchestrator, fallback mode, and Groq mocking."""

from unittest.mock import MagicMock

from agents.groq_client import GroqReasoningClient
from agents.orchestrator import AgentOrchestrator
from agents.schemas import AgentMode
from agents.specialists import FALLBACK_LABEL
from sample_data.sample_scenario import build_sample_mission_report


def test_orchestrator_fallback_without_api_key():
    sample = build_sample_mission_report()
    client = GroqReasoningClient(api_key="")
    orch = AgentOrchestrator(use_llm=True, groq_client=client)
    plan = orch.run(sample.vision, sample.georef_eval, sample.damage, sample.geospatial)

    assert len(plan.trace_log) == 6
    assert all(t.mode == AgentMode.FALLBACK for t in plan.trace_log)
    assert plan.ai_mode_summary == FALLBACK_LABEL
    assert len(plan.recommendations) >= 1
    assert all(r.notice == "Recommendation only, human decision required" for r in plan.recommendations)


def test_orchestrator_graceful_fallback_on_groq_error():
    sample = build_sample_mission_report()
    client = GroqReasoningClient(api_key="dummy-key")
    client.structured_reason = MagicMock(return_value=(None, "Simulated API timeout"))
    orch = AgentOrchestrator(use_llm=True, groq_client=client)
    plan = orch.run(sample.vision, sample.georef_eval, sample.damage, sample.geospatial)

    assert len(plan.trace_log) == 6
    assert all(t.status == "fallback" for t in plan.trace_log)
    assert plan.trace_log[0].error_detail == "Simulated API timeout"
