-- A cow may appear at more than one farm over time. Grain: farm + cow.
select farm_id, cow_id, min(event_date) as first_seen_date,
    max(event_date) as last_seen_date
from {{ ref('stg_sensor_events') }}
group by farm_id, cow_id
