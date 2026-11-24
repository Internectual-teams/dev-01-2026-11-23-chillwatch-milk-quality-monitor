"""PY-0002-W1-01: Chiller log export and cleaning script"""

from ingest.clean_logs import run_pipeline


def main():
    cleaned, rejected = run_pipeline()
    print(f"Clean rows: {len(cleaned)} | Rejected rows: {len(rejected)}")
    print("\nClean preview:")
    print(cleaned.head())
    print("\nRejected preview:")
    print(rejected[["batch_id", "temp_c", "reason"]])


if __name__ == "__main__":
    main()
    