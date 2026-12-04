from datetime import datetime, timedelta, timezone
from alerts.escalate import MockSender, escalate
from alerts.digest import build_route_digests

IST = timezone(timedelta(hours=5, minutes=30))


def _sample_high_alert(created_at: datetime) -> dict:
    return {
        "alert_id": "ALT-KC-07-20261125-AM",
        "batch_id": "KC-07-20261125-AM",
        "centre_id": "KC-07",
        "route_id": "R2",
        "supervisor_name": "Suresh Kumar",
        "level": "HIGH",
        "message": "ChillWatch: KC-07 Hosahalli AM batch HIGH risk (82%). Tank still 7.4°C after 3h.",
        "status": "PENDING",
        "created_at": created_at.isoformat(),
        "escalated_at": None,
    }


def test_no_escalation_at_44_minutes():
    created = datetime(2026, 11, 25, 8, 0, 0, tzinfo=IST)
    fixed_now = created + timedelta(minutes=44)
    alerts = [_sample_high_alert(created)]
    sender = MockSender()

    escalated = escalate(alerts, fixed_now, sender)

    assert escalated == []
    assert alerts[0]["status"] == "PENDING"
    assert alerts[0]["escalated_at"] is None
    assert len(sender.sent_messages) == 0


def test_escalation_at_46_minutes():
    created = datetime(2026, 11, 25, 8, 0, 0, tzinfo=IST)
    fixed_now = created + timedelta(minutes=46)
    alerts = [_sample_high_alert(created)]
    sender = MockSender()

    escalated = escalate(alerts, fixed_now, sender)

    assert len(escalated) == 1
    assert alerts[0]["status"] == "ESCALATED"
    assert alerts[0]["escalated_at"] == fixed_now.isoformat()
    assert len(sender.sent_messages) == 1
    assert "KC-07-20261125-AM" in sender.sent_messages[0]["message"]


def test_no_second_escalation():
    created = datetime(2026, 11, 25, 8, 0, 0, tzinfo=IST)
    first_now = created + timedelta(minutes=46)
    second_now = created + timedelta(minutes=65)
    alerts = [_sample_high_alert(created)]
    sender = MockSender()

    escalate(alerts, first_now, sender)
    second_escalated = escalate(alerts, second_now, sender)

    assert second_escalated == []
    assert len(sender.sent_messages) == 1


def test_digest_for_route_with_no_batches():
    fixed_now = datetime(2026, 11, 25, 19, 0, 0, tzinfo=IST)
    centres = {
        "KC-01": {"centre_id": "KC-01", "centre_name": "Maddur", "route_id": "R1"},
        "KC-99": {"centre_id": "KC-99", "centre_name": "Quiet Village", "route_id": "R6"},
    }
    risks = [
        {
            "batch_id": "KC-01-20261125-AM",
            "centre_id": "KC-01",
            "shift": "AM",
            "risk_level": "HIGH",
            "risk_score": 0.85,
            "top_reasons": ["Slow cooling"],
        }
    ]
    alerts = [
        {"alert_id": "ALT-1", "batch_id": "KC-01-20261125-AM", "centre_id": "KC-01", "route_id": "R1", "status": "ACKED"}
    ]

    digests = build_route_digests(risks=risks, centres=centres, alerts=alerts, now=fixed_now)
    by_route = {d["route_id"]: d for d in digests}

    assert "R6" in by_route
    r6 = by_route["R6"]
    assert r6["batch_counts"] == {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    assert r6["alerts_summary"] == {"acknowledged": 0, "escalated": 0}
    assert r6["top_riskiest_batches"] == []