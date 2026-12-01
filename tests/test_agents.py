"""Unit tests for Lane D 6-agent orchestrator, fallback mode, and Groq mocking."""

from threading import Barrier, Lock
from unittest.mock import MagicMock

from agents.groq_client import GroqReasoningClient
from agents.orchestrator import AgentOrchestrator
from agents.schemas import AgentMode
from agents.specialists import (
    FALLBACK_LABEL,
    run_damage_agent,
    run_geolocation_agent,
    run_report_agent,
    run_response_agent,
    run_spatial_agent,
    run_vision_agent,
)
from sample_data.sample_scenario import build_sample_mission_report


def test_each_specialist_supports_offline_fallback():
    sample = build_sample_mission_report()
    client = GroqReasoningClient(api_key="")

    outputs = [
        run_vision_agent(sample.vision, use_llm=False, client=client),
        run_geolocation_agent(sample.vision, sample.georef_eval, use_llm=False, client=client),
        run_damage_agent(sample.damage, use_llm=False, client=client),
        run_spatial_agent(sample.geospatial, use_llm=False, client=client),
        run_report_agent("Sample report summary", use_llm=False, client=client),
    ]
    response, response_trace, _ = run_response_agent(
        sample.vision,
        sample.damage,
        sample.geospatial,
        use_llm=False,
        client=client,
    )
    traces = [trace for _, trace in outputs] + [response_trace]

    assert len(traces) == 6
    assert all(trace.mode == AgentMode.FALLBACK for trace in traces)
    assert all(trace.status == "fallback" for trace in traces)
    assert all(result.summary for result, _ in outputs)
    assert response.recommendations
    assert all(
        recommendation.notice == "Recommendation only, human decision required"
        for recommendation in response.recommendations
    )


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


def test_orchestrator_runs_independent_agents_concurrently_and_keeps_trace_order():
    sample = build_sample_mission_report()
    client = GroqReasoningClient(api_key="dummy-key")
    barrier = Barrier(5)
    lock = Lock()
    call_count = 0

    def structured_reason(system_prompt, user_payload, response_model):
        nonlocal call_count
        with lock:
            call_count += 1
            current_call = call_count
        if current_call <= 5:
            barrier.wait(timeout=2)
        if "executive_summary" in response_model.model_fields:
            result = response_model.model_validate(
                {"executive_summary": "Plan", "recommendations": [], "inspection_areas": []}
            )
        else:
            result = response_model.model_validate({"summary": "Summary", "evidence_ids": []})
        return result, None

    client.structured_reason = structured_reason
    plan = AgentOrchestrator(use_llm=True, groq_client=client).run(
        sample.vision, sample.georef_eval, sample.damage, sample.geospatial
    )

    assert [trace.agent_name for trace in plan.trace_log] == [
        "Vision Agent",
        "Geolocation Agent",
        "Damage Assessment Agent",
        "Geospatial Intelligence Agent",
        "Emergency Response Agent",
        "Report Generation Agent",
    ]
    assert call_count == 6


def test_specialist_prompt_includes_india_tamil_nadu_and_navic_limits():
    sample = build_sample_mission_report()
    client = GroqReasoningClient(api_key="dummy-key")
    client.structured_reason = MagicMock(return_value=(object(), None))

    run_vision_agent(sample.vision, use_llm=True, client=client)

    prompt = client.structured_reason.call_args.args[0]
    assert "India" in prompt
    assert "Tamil Nadu" in prompt
    assert "NavIC" in prompt
    assert "Do not claim live receiver access" in prompt
