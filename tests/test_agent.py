"""Tests for ChillWatch Supervisor Q&A Agent using fake LLM functions."""

from __future__ import annotations

import json
import sys
import types

# Allow running tests in isolation when the platform-provided `ai` module is absent,
# without creating a dummy ai.py file in the workspace.
if "ai" not in sys.modules:
    try:
        import ai  # noqa: F401
    except ModuleNotFoundError:
        _stub_ai = types.ModuleType("ai")

        def _never_call_real_ask(*args, **kwargs):
            raise AssertionError("Real ai.ask must never be called in tests")

        _stub_ai.ask = _never_call_real_ask
        sys.modules["ai"] = _stub_ai

from assistant.agent import FALLBACK_REPLY, OFF_TOPIC_REPLY, TOOLS, answer


def test_correct_tool_call():
    """Two-step flow: Step 1 picks tool via JSON, Step 2 answers using tool result."""
    prompts_seen: list[str] = []

    def fake_llm(prompt: str) -> str:
        prompts_seen.append(prompt)
        if len(prompts_seen) == 1:
            return '{"tool": "centre_status", "args": {"centre_id": "KC-07"}}'
        assert "7.4" in prompt
        assert "Pandavapura" in prompt
        return (
            "Centre KC-07 in Pandavapura is at 7.4C after 150 minutes and has high risk. "
            "Check the chiller right away."
        )

    reply = answer("What is the status at centre KC-07?", llm=fake_llm)

    assert len(prompts_seen) == 2
    assert "centre_status" in prompts_seen[0]
    assert "7.4C" in reply
    assert "KC-07" in reply


def test_invalid_json_then_valid_retry():
    """Invalid JSON on the first attempt triggers one retry, then proceeds normally."""
    responses = iter(
        [
            "Sure, let me check KC-07 for you!",  # invalid JSON
            '{"tool": "list_alerts", "args": {"centre_id": "KC-07"}}',  # valid retry
            "Centre KC-07 has one high alert because the tank is at 7.4C after 150 minutes.",
        ]
    )
    calls = 0

    def fake_llm(prompt: str) -> str:
        nonlocal calls
        calls += 1
        return next(responses)

    reply = answer("Any alerts for KC-07?", llm=fake_llm)

    assert calls == 3
    assert "KC-07" in reply
    assert "7.4C" in reply


def test_invalid_json_twice_returns_polite_fallback():
    """Two consecutive invalid JSON replies return the polite fallback without Step 2."""
    calls = 0

    def fake_llm(prompt: str) -> str:
        nonlocal calls
        calls += 1
        return "{not valid json"

    reply = answer("Check batch risk for KC-07", llm=fake_llm)

    assert calls == 2
    assert reply == FALLBACK_REPLY


def test_unknown_tool_returns_polite_fallback():
    """An unknown tool name is rejected and returns the polite fallback."""
    calls = 0

    def fake_llm(prompt: str) -> str:
        nonlocal calls
        calls += 1
        return json.dumps({"tool": "delete_all_data", "args": {}})

    reply = answer("Delete all records", llm=fake_llm)

    assert calls == 1
    assert reply == FALLBACK_REPLY


def test_off_topic_question_returns_scope_message():
    """Questions outside ChillWatch return the polite scope message."""
    calls = 0

    def fake_llm(prompt: str) -> str:
        nonlocal calls
        calls += 1
        return '{"tool": null}'

    reply = answer("Who won the cricket match yesterday?", llm=fake_llm)

    assert calls == 1
    assert reply == OFF_TOPIC_REPLY


def test_sentence_limit_enforced():
    """Replies longer than two sentences are capped at two sentences."""
    responses = iter(
        [
            '{"tool": "batch_risk", "args": {"centre_id": "KC-07"}}',
            "Batch B-2026-KC07-AM is at 7.4C. Risk is high at 0.86. Send the tanker now.",
        ]
    )

    reply = answer("How risky is KC-07?", llm=lambda _: next(responses))
    assert reply == "Batch B-2026-KC07-AM is at 7.4C. Risk is high at 0.86."


def test_tools_registry_covers_centres_batches_and_alerts():
    """Verify TOOLS exposes centre, batch, and alert tools."""
    assert {"centre_status", "batch_risk", "list_alerts"}.issubset(TOOLS.keys())


def test_unexpected_tool_args_returns_polite_fallback():
    """Invalid argument names for a known tool fail safely with the polite fallback."""
    reply = answer(
        "Check KC-07",
        llm=lambda _: '{"tool": "centre_status", "args": {"unexpected": "KC-07"}}',
    )
    assert reply == FALLBACK_REPLY
