"""Supervisor Q&A Agent for ChillWatch Milk Quality Monitor."""

from __future__ import annotations

import json
import re
from typing import Any, Callable

from ai import ask

OFF_TOPIC_REPLY = "I can only help with ChillWatch centres, batches and alerts"
FALLBACK_REPLY = (
    "Sorry, I couldn't look up that ChillWatch information right now. "
    "Please ask again about a specific centre, batch, or alert."
)

# Representative ChillWatch state for Mandya & Hassan centres, batches, and alerts.
_CENTRES: dict[str, dict[str, Any]] = {
    "KC-01": {
        "centre_id": "KC-01",
        "village": "Maddur",
        "district": "Mandya",
        "shift": "AM",
        "tank_temp_c": 3.7,
        "target_temp_c": 4.0,
        "chiller_status": "normal",
        "minutes_since_collection": 140,
        "risk_level": "low",
    },
    "KC-07": {
        "centre_id": "KC-07",
        "village": "Pandavapura",
        "district": "Mandya",
        "shift": "AM",
        "tank_temp_c": 7.4,
        "target_temp_c": 4.0,
        "chiller_status": "slow_cooling",
        "minutes_since_collection": 150,
        "risk_level": "high",
    },
    "KC-14": {
        "centre_id": "KC-14",
        "village": "Channarayapatna",
        "district": "Hassan",
        "shift": "AM",
        "tank_temp_c": 5.1,
        "target_temp_c": 4.0,
        "chiller_status": "agitator_check_needed",
        "minutes_since_collection": 120,
        "risk_level": "medium",
    },
}

_BATCHES: dict[str, dict[str, Any]] = {
    "B-2026-KC01-AM": {
        "batch_id": "B-2026-KC01-AM",
        "centre_id": "KC-01",
        "shift": "AM",
        "volume_litres": 620,
        "current_temp_c": 3.7,
        "target_temp_c": 4.0,
        "minutes_since_collection": 140,
        "rejection_risk_score": 0.12,
        "risk_level": "low",
        "reasons": ["Cooling on track within 3-hour target"],
    },
    "B-2026-KC07-AM": {
        "batch_id": "B-2026-KC07-AM",
        "centre_id": "KC-07",
        "shift": "AM",
        "volume_litres": 840,
        "current_temp_c": 7.4,
        "target_temp_c": 4.0,
        "minutes_since_collection": 150,
        "rejection_risk_score": 0.86,
        "risk_level": "high",
        "reasons": [
            "Tank temperature is 7.4C after 150 minutes",
            "Unlikely to reach 4.0C within 180 minutes",
        ],
    },
    "B-2026-KC14-AM": {
        "batch_id": "B-2026-KC14-AM",
        "centre_id": "KC-14",
        "shift": "AM",
        "volume_litres": 510,
        "current_temp_c": 5.1,
        "target_temp_c": 4.0,
        "minutes_since_collection": 120,
        "rejection_risk_score": 0.54,
        "risk_level": "medium",
        "reasons": ["Cooling slowed after 90 minutes; stir milk and check agitator"],
    },
}

_ALERTS: list[dict[str, Any]] = [
    {
        "alert_id": "ALT-101",
        "centre_id": "KC-07",
        "batch_id": "B-2026-KC07-AM",
        "severity": "high",
        "reason": "Tank at 7.4C after 150 minutes; high plant rejection risk",
        "recommended_action": "Check chiller compressor and dispatch tanker early",
    },
    {
        "alert_id": "ALT-102",
        "centre_id": "KC-14",
        "batch_id": "B-2026-KC14-AM",
        "severity": "medium",
        "reason": "Cooling rate dropped at 120 minutes (5.1C)",
        "recommended_action": "Stir milk and inspect agitator",
    },
]


def centre_status(centre_id: str) -> dict[str, Any]:
    """Return current chiller and temperature status for a collection centre."""
    if not isinstance(centre_id, str) or not centre_id.strip():
        return {"error": "Invalid centre_id"}
    key = centre_id.strip().upper()
    if key in _CENTRES:
        return _CENTRES[key]
    return {"error": f"Centre {key} not found"}


def batch_risk(batch_id: str | None = None, centre_id: str | None = None) -> dict[str, Any]:
    """Return rejection risk details for a batch or centre, or all at-risk batches."""
    if batch_id is not None:
        if not isinstance(batch_id, str) or not batch_id.strip():
            return {"error": "Invalid batch_id"}
        key = batch_id.strip().upper()
        if key in _BATCHES:
            return _BATCHES[key]
        return {"error": f"Batch {key} not found"}

    if centre_id is not None:
        if not isinstance(centre_id, str) or not centre_id.strip():
            return {"error": "Invalid centre_id"}
        c_key = centre_id.strip().upper()
        matches = [b for b in _BATCHES.values() if b["centre_id"] == c_key]
        if matches:
            return {"centre_id": c_key, "batches": matches}
        return {"error": f"No batches found for centre {c_key}"}

    at_risk = [b for b in _BATCHES.values() if b["risk_level"] in ("high", "medium")]
    return {"at_risk_batches": at_risk}


def list_alerts(centre_id: str | None = None, severity: str | None = None) -> dict[str, Any]:
    """Return active ChillWatch supervisor alerts filtered by centre or severity."""
    results = _ALERTS
    if centre_id is not None:
        if not isinstance(centre_id, str) or not centre_id.strip():
            return {"error": "Invalid centre_id"}
        c_key = centre_id.strip().upper()
        results = [a for a in results if a["centre_id"] == c_key]
    if severity is not None:
        if not isinstance(severity, str) or not severity.strip():
            return {"error": "Invalid severity"}
        s_key = severity.strip().lower()
        results = [a for a in results if a["severity"] == s_key]
    return {"alerts": results, "count": len(results)}


TOOLS: dict[str, dict[str, Any]] = {
    "centre_status": {
        "description": "Get live tank temperature, chiller status, and risk level for a collection centre.",
        "args": {"centre_id": "Centre code such as 'KC-07'"},
        "fn": centre_status,
    },
    "batch_risk": {
        "description": "Get milk batch rejection risk score, cooling progress, and reasons.",
        "args": {
            "batch_id": "Optional batch ID such as 'B-2026-KC07-AM'",
            "centre_id": "Optional centre code such as 'KC-07'",
        },
        "fn": batch_risk,
    },
    "list_alerts": {
        "description": "List active ChillWatch alerts and recommended supervisor actions.",
        "args": {
            "centre_id": "Optional centre code such as 'KC-07'",
            "severity": "Optional severity filter: 'high' or 'medium'",
        },
        "fn": list_alerts,
    },
}


def _format_tools_description(tools: dict[str, dict[str, Any]]) -> str:
    """Format tool names, descriptions, and arguments for the tool-selection prompt."""
    lines: list[str] = []
    for name, spec in tools.items():
        args_desc = ", ".join(f"{k}: {v}" for k, v in spec.get("args", {}).items())
        lines.append(f"- {name}({args_desc}): {spec['description']}")
    return "\n".join(lines)


def _build_tool_prompt(question: str, tools: dict[str, dict[str, Any]], retry: bool = False) -> str:
    """Build Step 1 prompt asking the model to pick a tool as JSON only."""
    tools_text = _format_tools_description(tools)
    retry_note = (
        "\nYour previous reply was not valid JSON. Return ONLY valid JSON with no extra text."
        if retry
        else ""
    )
    return (
        "You are the ChillWatch Supervisor Q&A router for Kaveri Valley Milk Producers' Cooperative.\n"
        "Available TOOLS:\n"
        f"{tools_text}\n\n"
        "Reply with JSON ONLY (no markdown, no explanation):\n"
        '- If a tool fits: {"tool": "<name>", "args": {...}}\n'
        '- If the question is outside ChillWatch centres, batches, or alerts, or no tool fits: {"tool": null}\n'
        f"{retry_note}\n"
        f"Question: {question}"
    )


def _build_answer_prompt(question: str, tool_name: str, result: Any) -> str:
    """Build Step 2 prompt asking the model to summarize only facts from the tool result."""
    return (
        "You are the ChillWatch Supervisor Q&A assistant.\n"
        "Write a clear reply of AT MOST TWO SENTENCES answering the supervisor's question.\n"
        "Use ONLY facts present in the tool result below. Do not invent numbers, centres, or advice.\n\n"
        f"Question: {question}\n"
        f"Tool used: {tool_name}\n"
        f"Tool result: {json.dumps(result)}\n"
    )


def _parse_tool_choice(raw_reply: str) -> dict[str, Any] | None:
    """Parse and validate the Step 1 JSON tool choice; return None if invalid."""
    if not isinstance(raw_reply, str):
        return None
    text = raw_reply.strip()
    if text.startswith("```") and text.endswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3:
            text = "\n".join(lines[1:-1]).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None

    if not isinstance(parsed, dict) or "tool" not in parsed:
        return None

    tool_name = parsed["tool"]
    if tool_name is None:
        return {"tool": None, "args": {}}

    if not isinstance(tool_name, str) or not tool_name.strip():
        return None

    args = parsed.get("args", {})
    if args is None:
        args = {}
    if not isinstance(args, dict):
        return None

    return {"tool": tool_name.strip(), "args": args}


def _limit_to_two_sentences(text: str) -> str:
    """Trim whitespace and cap response at two sentences without breaking decimals."""
    cleaned = text.strip()
    if not cleaned:
        return FALLBACK_REPLY
    sentences = re.split(r"(?<=[.!?])\s+", cleaned)
    return " ".join(sentences[:2])


def answer(question: str, llm: Callable[[str], str] = ask) -> str:
    """Answer a supervisor question using a two-step JSON tool call and grounded reply."""
    if not isinstance(question, str) or not question.strip():
        return OFF_TOPIC_REPLY

    # Step 1: Ask the model to choose a tool as JSON; retry once on invalid JSON.
    choice = None
    for attempt in range(2):
        raw_choice = llm(_build_tool_prompt(question, TOOLS, retry=(attempt == 1)))
        choice = _parse_tool_choice(raw_choice)
        if choice is not None:
            break

    if choice is None:
        return FALLBACK_REPLY

    tool_name = choice["tool"]
    if tool_name is None:
        return OFF_TOPIC_REPLY

    tool_spec = TOOLS.get(tool_name)
    if tool_spec is None:
        return FALLBACK_REPLY

    # Step 2: Execute the validated tool and ask the model to answer from the result only.
    try:
        tool_result = tool_spec["fn"](**choice["args"])
    except (TypeError, ValueError):
        return FALLBACK_REPLY

    final_reply = llm(_build_answer_prompt(question, tool_name, tool_result))
    if not isinstance(final_reply, str):
        return FALLBACK_REPLY
    return _limit_to_two_sentences(final_reply)
