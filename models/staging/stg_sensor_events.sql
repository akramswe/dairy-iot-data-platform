select
    event_id,
    farm_id,
    cow_id,
    event_ts,
    date(event_ts) as event_date,
    temperature_c,
    activity_steps,
    rumination_minutes,
    water_liters
from {{ source('raw', 'sensor_events') }}
