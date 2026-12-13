import os
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from dairy.quality import FIELDS

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "dairy.sqlite"
DUCKDB_PATH = Path(os.getenv("DUCKDB_PATH", str(ROOT / "data" / "dairy.duckdb")))
MODELS = ("staging/stg_sensor_events", "marts/dim_cows", "marts/fct_cow_daily", "marts/fct_farm_daily")


def load_local(rows: list[dict], path: Path = DEFAULT_DB, engine: str = "sqlite") -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    if engine == "duckdb":
        import duckdb
        connection = duckdb.connect(str(path))
        table, timestamp_type = "raw.sensor_events", "TIMESTAMPTZ"
        connection.execute("SET TimeZone='UTC'")
        connection.execute("CREATE SCHEMA IF NOT EXISTS raw")
    else:
        connection = sqlite3.connect(path)
        table, timestamp_type = "raw_sensor_events", "TEXT"
    with closing(connection) as con:
        con.execute(f"""CREATE TABLE IF NOT EXISTS {table} (
            event_id VARCHAR PRIMARY KEY, farm_id VARCHAR NOT NULL, cow_id VARCHAR NOT NULL,
            event_ts {timestamp_type} NOT NULL, temperature_c DOUBLE NOT NULL,
            activity_steps INTEGER NOT NULL, rumination_minutes INTEGER NOT NULL,
            water_liters DOUBLE NOT NULL)""")
        before = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        if rows:
            con.executemany(f"INSERT INTO {table} VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(event_id) DO NOTHING",
                            [tuple(row[k] for k in FIELDS) for row in rows])
        after = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        con.commit()
    return after - before


def render_sql(sql: str) -> str:
    """Resolve only this project's simple dbt references for the SQLite demo."""
    sql = re.sub(r"\{\{\s*source\('raw',\s*'sensor_events'\)\s*\}\}", "raw_sensor_events", sql)
    sql = re.sub(r"\{\{\s*ref\('([a-z_]+)'\)\s*\}\}", r"\1", sql)
    if "{{" in sql or "{%" in sql:
        raise ValueError("Unsupported dbt syntax in local demo")
    return sql.strip().rstrip(";")


def build_local(path: Path = DEFAULT_DB) -> dict:
    """Run the same model SELECTs locally; this is not a dbt execution."""
    with closing(sqlite3.connect(path)) as con:
        with con:
            con.execute("BEGIN")
            for model in MODELS:
                name = model.split("/")[-1]
                sql = render_sql((ROOT / "models" / (model + ".sql")).read_text())
                con.execute(f"DROP TABLE IF EXISTS {name}")
                con.execute(f"CREATE TABLE {name} AS {sql}")
            for test in sorted((ROOT / "dbt_tests").glob("*.sql")):
                if con.execute(render_sql(test.read_text())).fetchone() is not None:
                    raise ValueError(f"Data quality check failed: {test.stem}")
            return {m.split("/")[-1]: con.execute(f"SELECT COUNT(*) FROM {m.split('/')[-1]}").fetchone()[0] for m in MODELS}


def load_bigquery(rows: list[dict]) -> int:
    """Load into a short-lived staging table, then insert unseen event IDs."""
    from google.cloud import bigquery
    project = os.environ["GCP_PROJECT"]
    dataset = os.getenv("BQ_RAW_DATASET", "dairy_raw")
    location = os.getenv("BQ_LOCATION", "EU")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", project) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", dataset):
        raise ValueError("Invalid GCP project or dataset identifier")
    client = bigquery.Client(project=project, location=location)
    ds = bigquery.Dataset(f"{project}.{dataset}")
    ds.location = location
    client.create_dataset(ds, exists_ok=True)
    types = ("STRING", "STRING", "STRING", "TIMESTAMP", "FLOAT", "INTEGER", "INTEGER", "FLOAT")
    schema = [bigquery.SchemaField(name, kind, mode="REQUIRED") for name, kind in zip(FIELDS, types)]
    dest = f"{project}.{dataset}.sensor_events"
    table = bigquery.Table(dest, schema=schema)
    table.time_partitioning = bigquery.TimePartitioning(field="event_ts")
    table.clustering_fields = ["farm_id", "cow_id"]
    client.create_table(table, exists_ok=True)
    if not rows:
        return 0
    staging = f"{project}.{dataset}.stage_{uuid4().hex}"
    stage = bigquery.Table(staging, schema=schema)
    stage.expires = datetime.now(timezone.utc) + timedelta(hours=2)
    client.create_table(stage)
    try:
        job_config = bigquery.LoadJobConfig(schema=schema, write_disposition="WRITE_TRUNCATE")
        client.load_table_from_json(rows, staging, job_config=job_config).result()
        columns = ", ".join(FIELDS)
        values = ", ".join(f"S.{field}" for field in FIELDS)
        job = client.query(f"""MERGE `{dest}` T USING `{staging}` S ON T.event_id = S.event_id
            WHEN NOT MATCHED THEN INSERT ({columns}) VALUES ({values})""")
        job.result()
        return int(job.num_dml_affected_rows or 0)
    finally:
        client.delete_table(staging, not_found_ok=True)
