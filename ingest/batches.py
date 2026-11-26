"""Build the validated batch register linked to cleaned chiller readings."""

from __future__ import annotations

import argparse
from collections import Counter
import numbers
from pathlib import Path
import re
import sys
from typing import Any

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ingest.clean_logs import (  # noqa: E402
    DEFAULT_CLEAN_PATH,
    DEFAULT_RAW_PATH,
    DEFAULT_REJECTED_PATH,
    run_pipeline as clean_logs_pipeline,
)

DEFAULT_REGISTER_PATH = Path("ingest/raw/collection_register.csv")
DEFAULT_BATCHES_PATH = Path("shared/batches.csv")

REGISTER_COLUMNS = [
    "batch_id",
    "centre_id",
    "shift",
    "collected_at",
    "litres",
    "plant_result",
]
BATCHES_COLUMNS = [*REGISTER_COLUMNS, "has_readings"]
VALID_SHIFTS = {"AM", "PM"}
VALID_PLANT_RESULTS = {"ACCEPTED", "REJECTED", ""}
WHOLE_NUMBER_RE = re.compile(r"^(?:\d{1,3}(?:,\d{3})+|\d+)$")


def _resolve_input_path(path: Path) -> Path:
    if path.exists():
        return path
    candidate = REPO_ROOT / path
    return candidate if candidate.exists() else path


def _resolve_output_path(path: Path) -> Path:
    if path.is_absolute():
        return path
    if (REPO_ROOT / "ingest").exists() and not Path("ingest").exists():
        return REPO_ROOT / path
    return path


def _load_frame(source: pd.DataFrame | str | Path) -> pd.DataFrame:
    if isinstance(source, pd.DataFrame):
        return source.copy()
    resolved = _resolve_input_path(Path(source))
    return pd.read_csv(resolved, dtype=str, keep_default_na=False)


def _is_blank(value: Any) -> bool:
    return value is None or pd.isna(value) or str(value).strip() == ""


def _parse_positive_int(value: Any) -> int | None:
    """Parse a positive whole number, accepting comma-separated thousands like '1,200'."""
    if isinstance(value, bool) or _is_blank(value):
        return None
    if isinstance(value, numbers.Integral):
        parsed = int(value)
        return parsed if parsed > 0 else None
    if isinstance(value, numbers.Real):
        as_float = float(value)
        return int(as_float) if as_float.is_integer() and as_float > 0 else None

    text = str(value).strip()
    if not WHOLE_NUMBER_RE.match(text):
        return None
    parsed = int(text.replace(",", ""))
    return parsed if parsed > 0 else None


def _normalize_plant_result(value: Any) -> str | None:
    if _is_blank(value):
        return ""
    normalized = str(value).strip().upper()
    return normalized if normalized in VALID_PLANT_RESULTS else None


def _normalize_shift(value: Any) -> str | None:
    if _is_blank(value):
        return None
    normalized = str(value).strip().upper()
    return normalized if normalized in VALID_SHIFTS else None


def build_batches_with_summary(
    register: pd.DataFrame | str | Path,
    readings: pd.DataFrame | str | Path,
    output_path: str | Path | None = DEFAULT_BATCHES_PATH,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Validate register rows, link to readings, write shared/batches.csv, and return (df, summary)."""
    reg_df = _load_frame(register)
    missing_cols = [c for c in REGISTER_COLUMNS if c not in reg_df.columns]
    if missing_cols:
        raise ValueError(f"Missing required register columns: {missing_cols}")

    readings_df = _load_frame(readings)
    if "batch_id" not in readings_df.columns:
        raise ValueError("Readings data must contain a 'batch_id' column")

    reading_batch_ids = {
        str(bid).strip()
        for bid in readings_df["batch_id"].dropna()
        if str(bid).strip() != ""
    }

    rejected: Counter[str] = Counter()
    seen_batches: set[str] = set()
    cleaned_rows: list[dict[str, Any]] = []

    for _, row in reg_df.iterrows():
        if _is_blank(row["batch_id"]) or _is_blank(row["centre_id"]):
            rejected["missing_id"] += 1
            continue

        batch_id = str(row["batch_id"]).strip()
        centre_id = str(row["centre_id"]).strip()

        if batch_id in seen_batches:
            rejected["duplicate_batch_id"] += 1
            continue

        shift = _normalize_shift(row["shift"])
        if shift is None:
            rejected["invalid_shift"] += 1
            continue

        parsed_ts = pd.to_datetime(row["collected_at"], errors="coerce", format="mixed")
        if pd.isna(parsed_ts):
            rejected["invalid_collected_at"] += 1
            continue
        collected_at = parsed_ts.strftime("%Y-%m-%dT%H:%M:%S")

        litres = _parse_positive_int(row["litres"])
        if litres is None:
            rejected["invalid_litres"] += 1
            continue

        plant_result = _normalize_plant_result(row["plant_result"])
        if plant_result is None:
            rejected["invalid_plant_result"] += 1
            continue

        seen_batches.add(batch_id)
        cleaned_rows.append(
            {
                "batch_id": batch_id,
                "centre_id": centre_id,
                "shift": shift,
                "collected_at": collected_at,
                "litres": int(litres),
                "plant_result": plant_result,
                "has_readings": batch_id in reading_batch_ids,
            }
        )

    batches_df = pd.DataFrame(cleaned_rows, columns=BATCHES_COLUMNS)
    batches_df["litres"] = batches_df["litres"].astype("int64")
    batches_df["has_readings"] = batches_df["has_readings"].astype(bool)

    if output_path is not None:
        out = _resolve_output_path(Path(output_path))
        out.parent.mkdir(parents=True, exist_ok=True)
        batches_df.to_csv(out, index=False)

    without_readings = batches_df.loc[~batches_df["has_readings"], "batch_id"].tolist()
    summary = {
        "rows_read": int(len(reg_df)),
        "rows_cleaned": int(len(batches_df)),
        "rows_rejected": dict(rejected),
        "batches_without_readings": without_readings,
        "batches_without_readings_count": len(without_readings),
    }
    return batches_df, summary


def build_batches(
    register: pd.DataFrame | str | Path,
    readings: pd.DataFrame | str | Path,
    output_path: str | Path | None = DEFAULT_BATCHES_PATH,
) -> pd.DataFrame:
    """Validate collection register rows, link readings, and write shared/batches.csv."""
    batches_df, _ = build_batches_with_summary(register, readings, output_path=output_path)
    return batches_df


def _format_rejections(reasons: dict[str, int]) -> str:
    if not reasons:
        return "none"
    return ", ".join(f"{reason}={count}" for reason, count in sorted(reasons.items()))


def _summarize_rejected_logs(rejected_df: pd.DataFrame) -> dict[str, int]:
    if rejected_df.empty or "reason" not in rejected_df.columns:
        return {}
    counts: Counter[str] = Counter()
    for reason_text in rejected_df["reason"].dropna().astype(str):
        for part in reason_text.split(";"):
            label = part.strip()
            if label:
                counts[label] += 1
    return dict(counts)


def run_pipeline(
    register_path: str | Path = DEFAULT_REGISTER_PATH,
    raw_logs_path: str | Path = DEFAULT_RAW_PATH,
    clean_logs_path: str | Path = DEFAULT_CLEAN_PATH,
    rejected_logs_path: str | Path = DEFAULT_REJECTED_PATH,
    batches_out: str | Path = DEFAULT_BATCHES_PATH,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run chiller log cleaning and batch register build, printing a quality summary."""
    clean_readings_df, rejected_readings_df = clean_logs_pipeline(
        raw_path=Path(raw_logs_path),
        clean_path=Path(clean_logs_path),
        rejected_path=Path(rejected_logs_path),
    )
    batches_df, batches_summary = build_batches_with_summary(
        register_path, clean_readings_df, output_path=batches_out
    )

    readings_read = len(clean_readings_df) + len(rejected_readings_df)
    readings_rejected_counts = _summarize_rejected_logs(rejected_readings_df)

    print("=== ChillWatch Data Quality Summary ===")
    print(
        f"Chiller readings : rows_read={readings_read}, "
        f"rows_cleaned={len(clean_readings_df)}, "
        f"rows_rejected={len(rejected_readings_df)} "
        f"({_format_rejections(readings_rejected_counts)})"
    )
    print(
        f"Batch register   : rows_read={batches_summary['rows_read']}, "
        f"rows_cleaned={batches_summary['rows_cleaned']}, "
        f"rows_rejected={sum(batches_summary['rows_rejected'].values())} "
        f"({_format_rejections(batches_summary['rows_rejected'])})"
    )
    missing_ids = ", ".join(batches_summary["batches_without_readings"]) or "none"
    print(
        f"Batches without readings: {batches_summary['batches_without_readings_count']} "
        f"({missing_ids})"
    )
    return clean_readings_df, batches_df


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Clean chiller logs and build the ChillWatch batch register."
    )
    parser.add_argument("--register", default=str(DEFAULT_REGISTER_PATH))
    parser.add_argument("--raw-logs", default=str(DEFAULT_RAW_PATH))
    parser.add_argument("--clean-logs-out", default=str(DEFAULT_CLEAN_PATH))
    parser.add_argument("--rejected-logs-out", default=str(DEFAULT_REJECTED_PATH))
    parser.add_argument("--batches-out", default=str(DEFAULT_BATCHES_PATH))
    args = parser.parse_args()
    run_pipeline(
        register_path=args.register,
        raw_logs_path=args.raw_logs,
        clean_logs_path=args.clean_logs_out,
        rejected_logs_path=args.rejected_logs_out,
        batches_out=args.batches_out,
    )


if __name__ == "__main__":
    main()
