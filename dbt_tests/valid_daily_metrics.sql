select * from {{ ref('fct_cow_daily') }}
where reading_count <= 0 or high_temp_readings > reading_count
    or review_flag not in (0, 1) or total_steps < 0 or total_water_liters < 0
    or total_rumination_minutes < 0 or total_rumination_minutes > 60 * reading_count
