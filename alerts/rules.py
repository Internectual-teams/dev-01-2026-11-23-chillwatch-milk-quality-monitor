import argparse
import csv
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

IST = timezone(timedelta(hours=5, minutes=30))


def load_centres(csv_path: Path) -> Dict[str, Dict[str, str]]:
    """Loads centres CSV into a dict keyed by centre_id."""
    centres: Dict[str, Dict[str, str]] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cid = row["centre_id"].strip()
            centres[cid] = {k.strip(): v.strip() for k, v in row.items()}
    return centres


def load_json_list(path: Path) -> List[Dict[str, Any]]:
    """Reads a JSON list from disk, returning [] if file does not exist or is empty."""
    if not path.exists():
        return []
    content = path.read_text(encoding="utf-8").strip()
    if not content:
        return []
    return json.loads(content)


def format_sms_message(
    centre_id: str,
    centre_name: str,
    shift: str,
    risk_pct: int,
    first_reason: str,
) -> str:
    """
    Formats a supervisor alert strictly under 160 characters.
    Includes centre_id, centre_name, shift, risk percentage, and first top_reason.
    Example:
    ChillWatch: KC-07 Hosahalli AM batch HIGH risk (82%). Tank still 7.4°C after 3h. Check chiller and stir milk.
    """
    reason_clean = first_reason.strip().rstrip(".")
    prefix = f"ChillWatch: {centre_id} {centre_name} {shift} batch HIGH risk ({risk_pct}%). "
    full_msg = f"{prefix}{reason_clean}."

    if len(full_msg) < 160:
        return full_msg

    # Truncate reason cleanly so total length stays strictly under 160 characters
    max_reason_len = 159 - len(prefix) - 4  # room for "..." + "."
    if max_reason_len > 0:
        return f"{prefix}{reason_clean[:max_reason_len].rstrip()}..."
    return full_msg[:156] + "..."


def build_alerts(
    risks: List[Dict[str, Any]],
    centres: Dict[str, Dict[str, str]],
    now: Optional[str] = None,
    existing_outbox: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """
    Converts HIGH-risk batches into supervisor alerts matching shared/alerts_outbox.json contract:
    {alert_id, batch_id, centre_id, route_id, supervisor_name, level, message, status, created_at, escalated_at}
    - HIGH: creates alert immediately with status PENDING
    - MEDIUM: skipped here (handled by digest)
    - LOW: ignored
    - Idempotent: skips any batch_id already present in existing_outbox
    """
    timestamp = now or datetime.now(IST).isoformat()
    existing_items = existing_outbox or []
    alerted_batch_ids: Set[str] = {
        item["batch_id"] for item in existing_items if "batch_id" in item
    }

    new_alerts: List[Dict[str, Any]] = []

    for batch in risks:
        if str(batch.get("risk_level", "")).upper() != "HIGH":
            continue

        batch_id = batch["batch_id"]
        if batch_id in alerted_batch_ids:
            continue

        centre_id = batch["centre_id"]
        centre_info = centres.get(centre_id, {})
        centre_name = centre_info.get("centre_name", centre_id)
        shift = batch.get("shift", "")

        raw_score = float(batch.get("risk_score", 0))
        risk_pct = round(raw_score * 100) if raw_score <= 1.0 else round(raw_score)

        reasons = batch.get("top_reasons") or ["High spoilage risk detected"]
        first_reason = str(reasons[0])

        message = format_sms_message(
            centre_id=centre_id,
            centre_name=centre_name,
            shift=shift,
            risk_pct=risk_pct,
            first_reason=first_reason,
        )

        alert_record = {
            "alert_id": f"ALT-{batch_id}",
            "batch_id": batch_id,
            "centre_id": centre_id,
            "route_id": centre_info.get("route_id", ""),
            "supervisor_name": centre_info.get("supervisor_name", ""),
            "level": "HIGH",
            "message": message,
            "status": "PENDING",
            "created_at": timestamp,
            "escalated_at": None,
        }

        new_alerts.append(alert_record)
        alerted_batch_ids.add(batch_id)

    return new_alerts


def run_cli(
    risks_path: Path,
    centres_path: Path,
    outbox_path: Path,
    now: Optional[str] = None,
) -> List[Dict[str, Any]]:
    risks = load_json_list(risks_path)
    centres = load_centres(centres_path)
    existing_outbox = load_json_list(outbox_path)

    new_alerts = build_alerts(
        risks=risks,
        centres=centres,
        now=now,
        existing_outbox=existing_outbox,
    )

    combined_outbox = existing_outbox + new_alerts
    outbox_path.parent.mkdir(parents=True, exist_ok=True)
    outbox_path.write_text(
        json.dumps(combined_outbox, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return new_alerts


def main() -> None:
    parser = argparse.ArgumentParser(
        description="ChillWatch Supervisor Alert Rules CLI"
    )
    parser.add_argument(
        "--risks",
        type=Path,
        default=Path("alerts/sample/batch_risk_sample.json"),
        help="Path to batch risk JSON file",
    )
    parser.add_argument(
        "--centres",
        type=Path,
        default=Path("alerts/sample/centres_sample.csv"),
        help="Path to centres CSV file",
    )
    parser.add_argument(
        "--outbox",
        type=Path,
        default=Path("shared/alerts_outbox.json"),
        help="Path to shared alerts outbox JSON file",
    )
    parser.add_argument(
        "--now",
        type=str,
        default=None,
        help="Optional ISO timestamp override",
    )
    args = parser.parse_args()

    created = run_cli(
        risks_path=args.risks,
        centres_path=args.centres,
        outbox_path=args.outbox,
        now=args.now,
    )
    print(f"Created {len(created)} new alert(s). Outbox saved to {args.outbox}.")


if __name__ == "__main__":
    main()
