-- The number of laundering transactions, and of those with a known scheme, must match the raw files.
with counts as (
    select
        (select count(*) from {{ source('raw', 'transactions') }} where is_laundering = '1') as raw_laundering,
        (select count(*) from {{ source('raw', 'pattern_transactions') }}) as raw_with_scheme,
        count(*) filter (where is_laundering) as final_laundering,
        count(*) filter (where is_laundering and scheme_id is not null) as final_with_scheme
    from {{ ref('transaction_labels') }}
)

select *
from counts
where raw_laundering <> final_laundering or raw_with_scheme <> final_with_scheme
