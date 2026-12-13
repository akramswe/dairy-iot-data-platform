select farm_id, cow_id, event_date
from {{ ref('fct_cow_daily') }}
group by farm_id, cow_id, event_date
having count(*) > 1
