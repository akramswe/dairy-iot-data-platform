select farm_id, event_date
from {{ ref('fct_farm_daily') }}
group by farm_id, event_date
having count(*) > 1
