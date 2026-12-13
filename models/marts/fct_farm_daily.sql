-- Only animals with readings contribute to this daily summary.
select farm_id, event_date,
    count(*) as observed_cows,
    sum(reading_count) as reading_count,
    sum(case when reading_count < 18 then 1 else 0 end) as low_coverage_cows,
    round(avg(avg_temperature_c), 2) as mean_cow_temperature_c,
    sum(review_flag) as flagged_cows,
    round(sum(total_water_liters), 2) as total_water_liters
from {{ ref('fct_cow_daily') }}
group by farm_id, event_date
