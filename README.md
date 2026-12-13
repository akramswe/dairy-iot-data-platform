# Dairy IoT Data Platform

A small data engineering project for processing hourly dairy sensor readings. It takes JSON Lines events, checks the input, loads the valid records into a warehouse and produces daily summaries for individual cows and farms.

The main idea is to see what happens between receiving raw sensor data and making it useful for reporting. I kept the data synthetic so the pipeline can be reproduced without access to farm devices or commercial datasets. The project is independent and is not affiliated with any sensor vendor.

## How it works

```mermaid
flowchart LR
    A[Synthetic JSONL] --> B[Python validation]
    B -->|Invalid records| C[Rejected JSONL]
    B -->|Valid unique events| D[(Raw events)]
    D --> E[dbt staging]
    E --> F[Cow dimension]
    E --> G[Daily cow metrics]
    G --> H[Daily farm metrics]
    H --> I[HTML batch report]
    G --> I
```

The loader supports SQLite for a quick offline demo, DuckDB for local dbt development and BigQuery for the cloud path. The SQL models are shared. SQLite runs their SELECT statements through a small local runner; it does not run dbt. The HTML report currently works with SQLite and DuckDB only.

## Quick start (no extra Python packages)

Python 3.11 or newer. From the repository root:

```bash
python -m dairy generate
python -m dairy ingest
python -m dairy build
python -m dairy report
python -m unittest discover -s tests -v
```

Open `data/report.html` in a browser. There is also a [sample report](docs/sample-report.html) from the default run. On GitHub, download the HTML file and open it locally, or enable GitHub Pages from the `docs` folder to serve it.

The generator creates hourly observations for 20 cows across three farms over 14 days. It also adds a duplicate and three invalid lines so the validation path can be checked without editing the data manually.

### Results from the default SQLite run

| Metric | Count |
| --- | ---: |
| Input lines | 6,724 |
| Valid unique events | 6,720 |
| Exact duplicates within the batch | 1 |
| Rejected lines | 3 |
| Cow dimension rows | 20 |
| Daily cow rows | 280 |
| Daily farm rows | 42 |
| New records on replay | 0 |

Rejected records are written to `data/rejected.jsonl` with their input line and rejection reason. The same file can be loaded again without increasing the raw event count.

To simulate another day:

```bash
python -m dairy generate --start 2025-01-15 --days 1 --output data/next.jsonl --clean
python -m dairy ingest --input data/next.jsonl --rejects data/next-rejected.jsonl
python -m dairy build
python -m dairy report
```

## Local dbt development

Use a separate virtual environment for the adapter. Python 3.12 is the recommended version for the optional dependencies.

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-dbt.txt
python -m dairy generate
python -m dairy ingest --target duckdb
dbt build --profiles-dir . --target dev
python -m dairy report --target duckdb
dbt docs generate --profiles-dir . --target dev
dbt docs serve --profiles-dir .
```

The DuckDB database is stored at `data/dairy.duckdb`. Raw events live in the `raw` schema and dbt models in `analytics`. `dbt build` creates the models and runs the generic and custom SQL tests.

## BigQuery deployment

This path uses Google Application Default Credentials rather than a committed service-account key. It requires a Google Cloud project, the BigQuery API, the Google Cloud CLI and permission to create datasets, tables and jobs. If datasets are pre-created by an administrator, use the same location for both datasets and grant the necessary table/job permissions. Review [BigQuery IAM](https://cloud.google.com/bigquery/docs/access-control) and your organization's policies first.

In a fresh Python 3.12 virtual environment, install the BigQuery adapter:

```bash
python -m pip install -r requirements-bigquery.txt
gcloud auth application-default login
export GCP_PROJECT=your-gcp-project-id
export BQ_LOCATION=EU
export BQ_RAW_DATASET=dairy_raw
export BQ_ANALYTICS_DATASET=dairy_analytics

python -m dairy generate
python -m dairy ingest --target bigquery
dbt debug --profiles-dir . --target bigquery
dbt build --profiles-dir . --target bigquery
```

On Windows PowerShell, replace `export NAME=value` with `$env:NAME = 'value'`.

The loader creates the raw dataset and a date-partitioned table (partitioned by `event_ts`, clustered by `farm_id` and `cow_id`). Each batch is loaded into a temporary staging table and merged by `event_id`. The staging table is removed after the merge and has a two-hour expiration as a fallback. dbt writes the transformed tables to the analytics dataset.

An example query to run in the BigQuery console (replace the project ID):

```sql
select event_date, farm_id, observed_cows, reading_count, flagged_cows
from `your-gcp-project-id.dairy_analytics.fct_farm_daily`
order by event_date desc, farm_id;
```

BigQuery queries, table storage and load/merge operations may incur costs depending on your account and usage. Use a disposable project or datasets for testing, set a budget alert, and remove only the demo datasets when finished. Do not put credentials in this repository.

**Verification status:** the offline SQLite pipeline and Python tests were executed successfully. The dbt adapters and Google Cloud path are provided but have not yet been executed against DuckDB/dbt or a real BigQuery project. The GitHub Actions workflow includes a separate DuckDB/dbt job to check the local adapter once the repository is uploaded. BigQuery still needs a real cloud integration test.

## Data model

| Model | Grain | Purpose |
| --- | --- | --- |
| `raw.sensor_events` | Event ID | Validated readings, append-only |
| `stg_sensor_events` | Event ID | Adds a UTC date for daily aggregation |
| `dim_cows` | Farm + cow | First and last observation dates |
| `fct_cow_daily` | Farm + cow + date | Temperature, steps, rumination, water and coverage |
| `fct_farm_daily` | Farm + date | Observed cows, coverage and review counts |

An example event:

```json
{
  "event_id": "cow-0001-2025010100",
  "farm_id": "farm-01",
  "cow_id": "cow-0001",
  "event_ts": "2025-01-01T00:00:00+00:00",
  "temperature_c": 38.5,
  "activity_steps": 96,
  "rumination_minutes": 22,
  "water_liters": 3.1
}
```

The input contract and modelling decisions are described in [docs/data-model.md](docs/data-model.md).

## Testing and design decisions

- Input checks cover required identifiers, timezone-aware timestamps, numeric ranges and integer counts. Invalid records do not reach the warehouse.
- An exact duplicate within one batch is skipped; conflicting duplicates within that batch are rejected. An event ID already stored in the warehouse is ignored (first-write-wins).
- The dbt tests check source keys, required fields, model grain, daily metric bounds and reconciliation of event counts across both fact tables.
- The local runner checks the singular SQL tests during the build. Python tests cover replay, second batches, invalid inputs, reproducibility, empty batches and report generation.
- The daily models are rebuilt after each load. Incremental models would make more sense for larger historical datasets, but a full refresh is easier to inspect at this scale.

## Docker

The Dockerfile contains the dependency-free SQLite demo. It does not install cloud adapters.

```bash
docker build -t dairy-iot .
docker volume create dairy-demo
docker run --rm -v dairy-demo:/app/data dairy-iot generate
docker run --rm -v dairy-demo:/app/data dairy-iot ingest
docker run --rm -v dairy-demo:/app/data dairy-iot build
docker run --name dairy-report -v dairy-demo:/app/data dairy-iot report
docker cp dairy-report:/app/data/report.html ./report.html
docker rm dairy-report
```

## Limitations and next steps

This is a batch project, not a streaming system. The generator produces synthetic hourly measurements, and the sample review flag is just a rule for demonstrating analytics, not a veterinary diagnosis. A cow with no readings on a given day is absent from the daily fact table; the coverage metric therefore only covers observed animals. The loader currently holds a batch in memory and assumes one writer. It does not reconcile changed payloads across batches or track all pipeline runs in an audit table.

Possible extensions are an incremental dbt model, a proper farm/cow registry to detect completely missing days, a run-level audit table and an event broker for streaming ingestion. I would start with the BigQuery integration test before adding more tools.

## Repository structure

```text
dairy/                 Python generator, validation, loading and reporting
models/                dbt sources, staging and marts
dbt_tests/             Custom SQL data checks
tests/                 Python unit and integration tests
docs/                  Data model notes and sample report
.github/workflows/     CI checks for SQLite and DuckDB/dbt
Dockerfile             Local demo container
profiles.yml           DuckDB and BigQuery connection settings
```

## References

- [dbt DuckDB setup](https://docs.getdbt.com/docs/local/connect-data-platform/duckdb-setup)
- [dbt BigQuery setup](https://docs.getdbt.com/docs/local/connect-data-platform/bigquery-setup)
- [BigQuery table schemas](https://cloud.google.com/bigquery/docs/schemas)

Portfolio: [Washim Akram](https://akramswe.github.io/) · [GitHub](https://github.com/akramswe)
