import argparse
import json
from pathlib import Path
from dairy.generate import generate
from dairy.quality import read_batch, write_rejections
from dairy.warehouse import DEFAULT_DB, DUCKDB_PATH, load_local, load_bigquery, build_local
from dairy.report import report


def main():
    parser = argparse.ArgumentParser(description="Dairy IoT batch data pipeline")
    commands = parser.add_subparsers(dest="command", required=True)
    gen = commands.add_parser("generate", help="Generate reproducible synthetic JSONL")
    gen.add_argument("--output", type=Path, default=Path("data/events.jsonl"))
    gen.add_argument("--cows", type=int, default=20)
    gen.add_argument("--days", type=int, default=14)
    gen.add_argument("--seed", type=int, default=42)
    gen.add_argument("--start", default="2025-01-01")
    gen.add_argument("--clean", action="store_true", help="Do not inject bad or duplicate rows")
    ingest = commands.add_parser("ingest", help="Validate and load an input batch")
    ingest.add_argument("--input", type=Path, default=Path("data/events.jsonl"))
    ingest.add_argument("--rejects", type=Path, default=Path("data/rejected.jsonl"))
    ingest.add_argument("--target", choices=["sqlite", "duckdb", "bigquery"], default="sqlite")
    ingest.add_argument("--database", type=Path)
    build = commands.add_parser("build", help="Run model SELECTs locally in SQLite (not dbt)")
    build.add_argument("--database", type=Path, default=DEFAULT_DB)
    dash = commands.add_parser("report", help="Export an offline HTML report")
    dash.add_argument("--target", choices=["sqlite", "duckdb"], default="sqlite")
    dash.add_argument("--database", type=Path)
    dash.add_argument("--output", type=Path, default=Path("data/report.html"))
    args = parser.parse_args()
    if args.command == "generate":
        print(f"Generated {generate(args.output, args.cows, args.days, args.seed, args.start, not args.clean):,} lines in {args.output}")
    elif args.command == "ingest":
        batch = read_batch(args.input)
        write_rejections(args.rejects, batch)
        if args.target == "bigquery":
            inserted = load_bigquery(batch.rows)
        else:
            path = args.database or (DUCKDB_PATH if args.target == "duckdb" else DEFAULT_DB)
            inserted = load_local(batch.rows, path, args.target)
        print(json.dumps({"input_lines": batch.total, "valid_unique": len(batch.rows),
            "duplicate_in_batch": batch.duplicates, "rejected": len(batch.rejected),
            "inserted": inserted, "existing_event_ids": len(batch.rows) - inserted}, indent=2))
    elif args.command == "build":
        print(json.dumps(build_local(args.database), indent=2))
    elif args.command == "report":
        report(args.database or (DUCKDB_PATH if args.target == "duckdb" else DEFAULT_DB), args.output, args.target)
        print(f"Report saved to {args.output}")


if __name__ == "__main__":
    main()
