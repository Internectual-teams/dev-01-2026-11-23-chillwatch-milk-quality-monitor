# pyrefly: ignore[missing-import]
"""Clean chiller logger exports and produce clean/rejected datasets."""

import io
from pathlib import Path
import re
import sys
from typing import Tuple

try:
    import pandas as pd
except ModuleNotFoundError:
    if "pyodide" in sys.modules or sys.platform == "emscripten":
        try:
            from pyodide.ffi import run_sync
            import micropip
            run_sync(micropip.install("pandas"))
        except Exception:
            try:
                import pyodide_js
                from pyodide.ffi import run_sync
                run_sync(pyodide_js.loadPackage("pandas"))
            except Exception:
                pass
        import pandas as pd
    else:
        raise


CONTRACT_COLUMNS = [
    "centre_id",
    "chiller_id",
    "batch_id",
    "shift",
    "reading_at",
    "temp_c",
    "litres_in_tank",
]

REQUIRED_FIELDS = [
    "centre_id",
    "chiller_id",
    "batch_id",
    "shift",
    "reading_at",
    "temp_c",
    "litres_in_tank",
]

DEFAULT_RAW_PATH = Path("ingest/raw/chiller_export.csv")
DEFAULT_CLEAN_PATH = Path("shared/chiller_readings_clean.csv")
DEFAULT_REJECTED_PATH = Path("ingest/output/rejected_rows.csv")


def _parse_timestamp_series(series: pd.Series) -> pd.Series:
    """Parse ISO and DD/MM/YYYY HH:MM timestamps into pandas Timestamps."""
    raw_str = series.astype(str).str.strip()
    parsed = pd.to_datetime(raw_str, format="ISO8601", errors="coerce")

    missing_mask = parsed.isna() & raw_str.ne("") & ~raw_str.str.lower().isin({"nan", "none", "nat"})
    if missing_mask.any():
        parsed_dmy = pd.to_datetime(
            raw_str[missing_mask],
            format="%d/%m/%Y %H:%M",
            errors="coerce",
        )
        parsed.loc[missing_mask] = parsed_dmy

    return parsed


def clean_readings(raw: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Clean raw chiller readings and return (clean_df, rejected_df)."""
    df = raw.copy()

    # Track exact duplicate rows before filtering
    dup_mask = df.duplicated(keep="first")

    # Normalize string whitespace and strip wrapping quotes on text/numeric text fields
    for col in df.select_dtypes(include=["object", "string"]).columns:
        is_missing = df[col].isna()
        df[col] = df[col].astype(str).str.strip().str.strip("'\"")
        df.loc[is_missing | df[col].str.lower().isin({"", "nan", "none", "null", "na", "<na>"}), col] = pd.NA

    # Parse temperature: convert comma decimals ('4,5' -> 4.5) and coerce non-numeric to NaN
    temp_str = df["temp_c"].astype("string")
    temp_clean_str = temp_str.str.replace(",", ".", regex=False)
    temp_num = pd.to_numeric(temp_clean_str, errors="coerce")

    # Parse volume to numeric
    litres_num = pd.to_numeric(df["litres_in_tank"], errors="coerce")

    # Parse timestamps
    parsed_dt = _parse_timestamp_series(df["reading_at"])

    # Build per-row rejection reasons
    reasons = [[] for _ in range(len(df))]

    for idx in range(len(df)):
        if dup_mask.iloc[idx]:
            reasons[idx].append("duplicate_row")
            continue

        missing_cols = [
            col for col in REQUIRED_FIELDS
            if pd.isna(df.iloc[idx].get(col))
        ]
        if missing_cols:
            reasons[idx].append(f"missing_required_field:{','.join(missing_cols)}")

        if pd.isna(parsed_dt.iloc[idx]):
            reasons[idx].append("invalid_timestamp")

        if pd.isna(temp_num.iloc[idx]):
            reasons[idx].append("invalid_or_missing_temperature")
        else:
            t_val = float(temp_num.iloc[idx])
            if t_val < -2.0 or t_val > 45.0:
                reasons[idx].append(f"out_of_range_temperature:{t_val}")

        if pd.isna(litres_num.iloc[idx]) or float(litres_num.iloc[idx]) <= 0:
            reasons[idx].append("invalid_litres_in_tank")

    reason_series = pd.Series(["; ".join(r) for r in reasons], index=df.index)
    rejected_mask = reason_series.ne("")

    # Assemble rejected DataFrame preserving original columns + reason
    rejected = df.loc[rejected_mask].copy()
    rejected["reason"] = reason_series.loc[rejected_mask]

    # Assemble clean DataFrame with contract columns, ISO timestamps, and float temp_c
    clean = pd.DataFrame(index=df.index[~rejected_mask])
    clean["centre_id"] = df.loc[~rejected_mask, "centre_id"].astype(str)
    clean["chiller_id"] = df.loc[~rejected_mask, "chiller_id"].astype(str)
    clean["batch_id"] = df.loc[~rejected_mask, "batch_id"].astype(str)
    clean["shift"] = df.loc[~rejected_mask, "shift"].astype(str)
    clean["reading_at"] = parsed_dt.loc[~rejected_mask].dt.strftime("%Y-%m-%dT%H:%M:%S")
    clean["temp_c"] = temp_num.loc[~rejected_mask].astype(float)
    clean["litres_in_tank"] = litres_num.loc[~rejected_mask].astype(float)

    clean = clean[CONTRACT_COLUMNS].reset_index(drop=True)
    rejected = rejected.reset_index(drop=True)

    return clean, rejected


def _read_raw_csv(raw_path: Path) -> pd.DataFrame:
    """Read raw CSV, gracefully handling single-quoted fields and standard formats."""
    try:
        return pd.read_csv(raw_path, dtype=str, keep_default_na=False)
    except (pd.errors.ParserError, Exception):
        try:
            return pd.read_csv(raw_path, dtype=str, keep_default_na=False, quotechar="'")
        except (pd.errors.ParserError, Exception):
            pattern = r"(^|,)\s*'([^'\r\n]*)'\s*(?=,|\r?$)"
            lines = []
            with open(raw_path, "r", encoding="utf-8-sig") as f:
                for line in f:
                    prev = None
                    curr = line
                    while prev != curr:
                        prev = curr
                        curr = re.sub(pattern, r'\1"\2"', curr)
                    lines.append(curr)
            return pd.read_csv(io.StringIO("".join(lines)), dtype=str, keep_default_na=False)


def run_pipeline(
    raw_path: Path = DEFAULT_RAW_PATH,
    clean_path: Path = DEFAULT_CLEAN_PATH,
    rejected_path: Path = DEFAULT_REJECTED_PATH,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Read raw CSV, clean readings, and save clean and rejected outputs."""
    raw_path = Path(raw_path)
    clean_path = Path(clean_path)
    rejected_path = Path(rejected_path)

    if not raw_path.exists():
        repo_root = Path(__file__).resolve().parent.parent
        if (repo_root / raw_path).exists():
            clean_path = repo_root / clean_path
            rejected_path = repo_root / rejected_path
            raw_path = repo_root / raw_path

    raw_df = _read_raw_csv(raw_path)
    clean_df, rejected_df = clean_readings(raw_df)

    clean_path.parent.mkdir(parents=True, exist_ok=True)
    rejected_path.parent.mkdir(parents=True, exist_ok=True)

    clean_df.to_csv(clean_path, index=False)
    rejected_df.to_csv(rejected_path, index=False)

    return clean_df, rejected_df


if __name__ == "__main__":
    cleaned, rejected_rows = run_pipeline()
    print(f"Clean rows: {len(cleaned)} | Rejected rows: {len(rejected_rows)}")