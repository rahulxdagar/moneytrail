-- US dollars per unit of each currency, worked out from the currency exchanges in the data.
-- Only training days are used, so nothing from the test period leaks in.
with exchanges as (

    select received_currency as currency, amount_paid as usd, amount_received as units
    from {{ ref('stg_transactions') }}
    where paid_currency = 'US Dollar' and received_currency <> 'US Dollar'
        and transacted_at < cast('{{ var("validation_start") }}' as timestamp)

    union all

    select paid_currency as currency, amount_received as usd, amount_paid as units
    from {{ ref('stg_transactions') }}
    where received_currency = 'US Dollar' and paid_currency <> 'US Dollar'
        and transacted_at < cast('{{ var("validation_start") }}' as timestamp)

)

-- Dividing the totals (not averaging each rate) keeps tiny, rounded amounts from skewing the result.
select currency, cast(sum(usd) as double) / cast(sum(units) as double) as usd_rate
from exchanges
group by currency

union all

select 'US Dollar' as currency, 1.0 as usd_rate
