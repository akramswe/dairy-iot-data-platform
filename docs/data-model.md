# Data model notes

## Source contract

Each JSONL line is one independent observation. The synthetic generator emits one observation per cow per UTC hour. Real devices may send more or fewer events; the loader does not enforce an hourly schedule.

| Field | Type | Validation / meaning |
| --- | --- | --- |
| event_id | string | Non-empty, max 200 characters; stable idempotency key |
| farm_id | string | Non-empty, max 200 characters |
| cow_id | string | Non-empty, max 200 characters |
| event_ts | timestamp | ISO 8601 with timezone, normalized to UTC |
| temperature_c | number | 30–45; illustrative accepted range |
| activity_steps | integer | 0–10,000 |
| rumination_minutes | integer | 0–60 |
| water_liters | number | 0–50 |

All fields are required. Unknown input keys are ignored. The thresholds are chosen to exercise the validation logic and are not medical or veterinary standards. The generated activity, rumination and water readings describe the preceding synthetic hourly observation interval; they are not cumulative counters.

## Grain and aggregation

`event_id` identifies a raw event. `dim_cows` identifies observed farm/cow pairs rather than assuming animals never move. `fct_cow_daily` groups events by farm, cow and UTC date. Water, rumination and steps are summed; temperature is averaged and the maximum is retained. `fct_farm_daily` groups those daily rows by farm and date; mean temperature is the unweighted mean of the per-cow daily averages (already rounded to two decimals), not the event-weighted mean.

The synthetic review rule requires at least 18 observations in a day and at least three readings of 39.5 °C or above. Low coverage means fewer than 18 observations. These definitions are for demonstration. Missing days with no readings are not represented. If the event frequency changes, the coverage rule needs revision.

## Replays and late-arriving data

The first valid record for a new ID is stored. Exact repeats in the same file are counted; conflicting same-file repeats are quarantined. Repeated IDs from later files are skipped, even if the payload differs. A correction policy would require a source revision number or another stable ordering field. Late-arriving events with new IDs are accepted and included the next time the daily models are rebuilt.

The generator derives IDs from cow and UTC hour, so changing the seed for the same dates does not create new events. Use a non-overlapping start date for new synthetic batches. A real feed should provide an event ID unique across devices and farms.

## Warehouse choices

SQLite makes the first run possible without dependencies. DuckDB allows testing the same dbt project on a local analytical database. BigQuery stores raw timestamps in a partitioned table with farm/cow clustering. The BigQuery MERGE uses the event ID across partitions; this is intentionally simple and can scan historical data. For large volumes, consider a bounded late-arrival window, partition-aware merging and incremental dbt models.

This is a single-writer demonstration. Production use would need an orchestrator, monitoring, schema migrations, retention rules, access control, and a strategy for concurrent writers and failed/retried loads. The rejected-record file contains raw source lines; if real inputs are used, it should be handled as potentially sensitive data rather than committed to version control.
