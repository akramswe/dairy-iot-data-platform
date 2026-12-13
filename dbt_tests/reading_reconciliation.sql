with totals as (
    select (select count(*) from {{ ref('stg_sensor_events') }}) as raw_count,
        (select coalesce(sum(reading_count), 0) from {{ ref('fct_cow_daily') }}) as cow_count,
        (select coalesce(sum(reading_count), 0) from {{ ref('fct_farm_daily') }}) as farm_count
)
select * from totals where raw_count != cow_count or raw_count != farm_count
