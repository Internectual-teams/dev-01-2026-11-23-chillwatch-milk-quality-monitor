from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Protocol


class AlertSender(Protocol):
    """Interface for sending escalation notifications."""

    def send(self, to: str, message: str) -> None:
        ...


class MockSender:
    """In-memory sender that records messages without sending real SMS/WhatsApp."""

    def __init__(self) -> None:
        self.sent_messages: List[Dict[str, str]] = []

    def send(self, to: str, message: str) -> None:
        self.sent_messages.append({"to": to, "message": message})


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value))


def escalate(
    alerts: List[Dict[str, Any]],
    now: datetime,
    sender: AlertSender,
    route_manager_contact: str = "ROUTE_MANAGER",
) -> List[Dict[str, Any]]:
    """
    Escalates HIGH alerts that are still PENDING more than 45 minutes after created_at.
    - Sets status = 'ESCALATED' and escalated_at = now.isoformat()
    - Calls sender.send(to, message) exactly once per newly escalated alert
    - Does NOT re-escalate alerts already marked ESCALATED or ACKED
    """
    current_dt = _parse_dt(now)
    escalated_now: List[Dict[str, Any]] = []

    for alert in alerts:
        level = str(alert.get("level") or alert.get("risk_level", "")).upper()
        status = str(alert.get("status", "")).upper()

        if level != "HIGH" or status != "PENDING":
            continue

        created_raw = alert.get("created_at")
        if not created_raw:
            continue

        created_dt = _parse_dt(created_raw)

        # Normalize timezone awareness if one is aware and the other is naive
        if created_dt.tzinfo is not None and current_dt.tzinfo is None:
            created_cmp = created_dt.replace(tzinfo=None)
        elif created_dt.tzinfo is None and current_dt.tzinfo is not None:
            created_cmp = created_dt.replace(tzinfo=current_dt.tzinfo)
        else:
            created_cmp = created_dt

        if (current_dt - created_cmp) > timedelta(minutes=45):
            alert["status"] = "ESCALATED"
            alert["escalated_at"] = current_dt.isoformat()

            route_id = alert.get("route_id", "UNKNOWN")
            centre_id = alert.get("centre_id", "UNKNOWN")
            batch_id = alert.get("batch_id", "UNKNOWN")
            supervisor = alert.get("supervisor_name", "Supervisor")
            original_msg = alert.get("message", "")

            escalation_msg = (
                f"ESCALATION [{route_id}]: Batch {batch_id} at {centre_id} "
                f"unanswered by {supervisor} for >45m. {original_msg}"
            )
            sender.send(route_manager_contact, escalation_msg)
            escalated_now.append(alert)

    return escalated_now