import argparse
import csv
import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

IST = timezone(timedelta(hours=5, minutes=30))


def build_route_digests(
    risks: List[Dict[str, Any]],
    centres: Dict[str, Dict[str, str]],
    alerts: Optional[List[Dict[str, Any]]] = None,
    now: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """
    Builds one 7 PM evening summary digest per route_id:
    - counts of HIGH, MEDIUM, and LOW batches
    - count of alerts acknowledged (ACKED) versus escalated (ESCALATED)
    - the top 3 riskiest batches sorted by risk_score descending
    """
    current_dt = now or datetime.now(IST)
    digest_time = current_dt.replace(hour=19, minute=0, second=0, microsecond=0).isoformat()
    alerts_list = alerts or []

    # Collect all distinct route_ids from centres, risks, and alerts
    route_ids = set()
    for c in centres.values():
        if c.get("route_id"):
            route_ids.add(c["route_id"])
    for r in risks:
        cid = r.get("centre_id", "")
        rid = r.get("route_id") or centres.get(cid, {}).get("route_id")
        if rid:
            route_ids.add(rid)
    for a in alerts_list:
        cid = a.get("centre_id", "")
        rid = a.get("route_id") or centres.get(cid, {}).get("route_id")
        if rid:
            route_ids.add(rid)

    digests: List[Dict[str, Any]] = []

    for route_id in sorted(route_ids):
        route_risks = []
        for r in risks:
            cid = r.get("centre_id", "")
            rid = r.get("route_id") or centres.get(cid, {}).get("route_id")
            if rid == route_id:
                route_risks.append(r)

        counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
        for r in route_risks:
            lvl = str(r.get("risk_level", "")).upper()
            if lvl in counts:
                counts[lvl] += 1

        route_alerts = []
        for a in alerts_list:
            cid = a.get("centre_id", "")
            rid = a.get("route_id") or centres.get(cid, {}).get("route_id")
            if rid == route_id:
                route_alerts.append(a)

        acked_count = sum(
            1 for a in route_alerts if str(a.get("status", "")).upper() in {"ACKED", "ACKNOWLEDGED"}
        )
        escalated_count = sum(
            1 for a in route_alerts if str(a.get("status", "")).upper() == "ESCALATED"
        )

        sorted_batches = sorted(
            route_risks,
            key=lambda b: float(b.get("risk_score", 0.0)),
            reverse=True,
        )[:3]

        top_three = [
            {
                "batch_id": b.get("batch_id"),
                "centre_id": b.get("centre_id"),
                "shift": b.get("shift"),
                "risk_level": b.get("risk_level"),
                "risk_score": float(b.get("risk_score", 0.0)),
                "top_reasons": b.get("top_reasons", []),
            }
            for b in sorted_batches
        ]

        digests.append(
            {
                "route_id": route_id,
                "generated_at": digest_time,
                "batch_counts": counts,
                "alerts_summary": {
                    "acknowledged": acked_count,
                    "escalated": escalated_count,
                },
                "top_riskiest_batches": top_three,
            }
        )

    return digests


def _load_centres(csv_path: Path) -> Dict[str, Dict[str, str]]:
    if not csv_path.exists():
        return {}
    centres: Dict[str, Dict[str, str]] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            cid = row["centre_id"].strip()
            centres[cid] = {k.strip(): v.strip() for k, v in row.items()}
    return centres


def _load_json(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8").strip()
    return json.loads(text) if text else []


def main() -> None:
    parser = argparse.ArgumentParser(description="Build 7 PM evening digest per route.")
    parser.add_argument("--risks", type=Path, default=Path("alerts/sample/batch_risk_sample.json"))
    parser.add_argument("--centres", type=Path, default=Path("alerts/sample/centres_sample.csv"))
    parser.add_argument("--outbox", type=Path, default=Path("shared/alerts_outbox.json"))
    parser.add_argument("--output", type=Path, default=Path("shared/evening_digest.json"))
    args = parser.parse_args()

    digests = build_route_digests(
        risks=_load_json(args.risks),
        centres=_load_centres(args.centres),
        alerts=_load_json(args.outbox),
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(digests, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Generated {len(digests)} route digest(s) -> {args.output}")


if __name__ == "__main__":
    main()