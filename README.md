# ChillWatch Milk Quality Monitor

**Team-Alpha** · Internectual Project Team · Sprint 2026-11-23 to 2026-11-29

## Client: Kaveri Valley Milk Producers' Cooperative

Kaveri Valley Milk Producers' Cooperative collects milk twice a day (AM and PM shifts) from 40 village collection centres around Mandya and Hassan. Each centre has a bulk milk chiller with a temperature logger that records the tank temperature every 15 minutes. Milk must cool to 4°C within about 3 hours of collection; batches that stay warm fail the lab test at the processing plant and the whole tank is rejected, which costs farmers a day's payment. Today the quality team only learns about a problem when the plant rejects a tanker. The cooperative's quality manager wants ChillWatch: clean the chiller logs, score each batch's rejection risk while the milk is still at the centre, alert the route supervisor in time to act (check the chiller, stir the milk, send the tanker early), let supervisors ask questions about their centres, and show everything on one dashboard that works on a phone.

**Sprint goal:** Warn route supervisors about milk batches likely to be rejected at the plant while the milk is still at the collection centre, with clear reasons and a phone-friendly dashboard.

## Team and parts

- **Ajithkumar**: Rejection-risk Model & Scoring (integration owner) (integration owner this week)

- **Niyati Bansal**: Batch Cooling Features (AI & ML)

- **Chaithanya Kumar Mandula**: Supervisor Q&A Agent (Agentic AI)

- **Divi Venkata Jeswanth Kumar **: Chiller Log Ingestion & Batch Register (Python)

- **Gowtham Babu**: Supervisor Dashboard (Full Stack)

- **sairam**: Supervisor Alerts Automation (AI Automation)

## Contract between the parts

## Repository structure

```
chillwatch/
├── README.md
├── run_all.py                 # integration owner: runs every part in order
├── shared/                    # files one part produces and other parts read
├── ingest/       (Divi)       # chiller log cleaning + batch register
├── features/     (Niyati)     # per-batch cooling features
├── risk_model/   (Ajith)      # rejection-risk model + scoring
├── alerts/       (Sairam)     # supervisor alert rules, escalation, digest
├── assistant/    (Chaithanya) # supervisor Q&A agent
└── dashboard/    (Gowtham)    # HTML/CSS/JS dashboard for supervisors
```

Every part keeps its own sample copies of the shared files in `<part>/sample/` so nobody waits for a teammate. When the owner's shared file is merged, switch the path (keep it configurable).

## Shared files (who owns what, and when it is ready)

| File | Produced by | Used by | Ready by | Columns / fields |
|---|---|---|---|---|
| `shared/centres.csv` | ingest (Divi) | alerts, assistant, dashboard | Day 2 | centre_id, centre_name, village, route_id, supervisor_name, supervisor_phone |
| `shared/chiller_readings_clean.csv` | ingest (Divi) | features, risk_model | Day 2 | centre_id, chiller_id, batch_id, shift (AM/PM), reading_at (ISO, IST), temp_c (float), litres_in_tank (int) |
| `shared/batches.csv` | ingest (Divi) | features, risk_model, dashboard | Day 4 | batch_id, centre_id, shift, collected_at, litres, plant_result (ACCEPTED / REJECTED / blank = not tested yet) |
| `shared/batch_features.csv` | features (Niyati) | risk_model | Day 2 | batch_id, centre_id, shift, litres, max_temp_c, minutes_to_4c, never_reached_4c (0/1), minutes_above_6c, avg_temp_first_hour, plant_result |
| `shared/batch_risk.json` | risk_model (Ajith) | alerts, assistant, dashboard | Day 4 | list of {batch_id, centre_id, shift, risk_score (0-1), risk_level (LOW/MEDIUM/HIGH), top_reasons [string], scored_at} |
| `shared/alerts_outbox.json` | alerts (Sairam) | assistant, dashboard | Day 4 | list of {alert_id, batch_id, centre_id, route_id, supervisor_name, level, message, status (PENDING/ACKED/ESCALATED), created_at, escalated_at} |

IDs: centre_id `KC-01`..`KC-40`, route_id `R1`..`R6`, chiller_id `CH-<centre number>`, batch_id `<centre_id>-<YYYYMMDD>-<AM|PM>` (for example `KC-07-20261123-AM`).

## Interfaces

- `ingest/clean_logs.py`: `clean_readings(raw: DataFrame) -> tuple[DataFrame, DataFrame]` returns (clean rows, rejected rows with a `reason` column). CLI: `python ingest/clean_logs.py`.
- `ingest/batches.py`: `build_batches(register: DataFrame, readings: DataFrame) -> DataFrame`.
- `features/build_features.py`: `build_features(readings: DataFrame, batches: DataFrame) -> DataFrame` (one row per batch).
- `risk_model/score.py`: `score_batches(features: DataFrame, model_path="risk_model/model.joblib") -> list[dict]` (fields as in `batch_risk.json`). Risk levels: LOW for scores below 0.35, MEDIUM for scores at least 0.35 and below 0.70, and HIGH for scores at least 0.70. The separate cost-based alert cutoff is 0.05, as recorded in `risk_model/threshold.json`.
- `alerts/rules.py`: `build_alerts(risks: list[dict], centres: DataFrame, now: datetime) -> list[dict]`; `alerts/escalate.py`: `escalate(alerts, now, sender) -> list[dict]`.
- `assistant/tools.py`: `list_high_risk(route_id=None)`, `centre_status(centre_id)`, `batch_detail(batch_id)`, `open_alerts(centre_id=None)`; `assistant/agent.py`: `answer(question: str, llm=ask) -> str`.
- `dashboard/`: static `index.html` + `styles.css` + `app.js`, reading `dashboard/data.js` which defines `window.CHILLWATCH = { centres: [...], risks: [...], alerts: [...] }` with the same fields as the shared files. The integration script regenerates `data.js` from `shared/`.

## Running the whole product

`python run_all.py` runs ingest → features → risk_model → alerts, then writes `dashboard/data.js`. Open `dashboard/index.html` to view the result. The workspace runs Python in the browser, so nothing here starts a web server or calls a teammate's running service: parts talk only through the shared files above.

## How we work

1. Create a branch named after your ticket key (for example `aiml-07-w5-02`). Never push directly to `main`.

2. Build your ticket in your part's folder. Commit often with clear messages.

3. Open a pull request into `main` and submit the PR link on your ticket in the Internectual workspace.

4. Review one teammate's pull request every week (comment and approve).

5. The integration owner merges approved pull requests, makes everything run together, updates this README with run steps and the live demo link.



_This repository is private during the sprint and becomes public afterwards so you can show it in your portfolio._