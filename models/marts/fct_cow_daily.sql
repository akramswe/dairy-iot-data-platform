-- Grain: farm + cow + UTC day. Flags are demo rules, not clinical advice.
with daily as (
    select farm_id, cow_id, event_date,
        count(*) as reading_count,
        round(avg(temperature_c), 2) as avg_temperature_c,
        max(temperature_c) as max_temperature_c,
        sum(activity_steps) as total_steps,
        sum(rumination_minutes) as total_rumination_minutes,
        round(sum(water_liters), 2) as total_water_liters,
        sum(case when temperature_c >= 39.5 then 1 else 0 end) as high_temp_readings
    from {{ ref('stg_sensor_events') }}
    group by farm_id, cow_id, event_date
)
select *, case when reading_count >= 18 and high_temp_readings >= 3
    then 1 else 0 end as review_flag
from daily
