select currency, usd_rate
from {{ ref('int_usd_rates') }}
