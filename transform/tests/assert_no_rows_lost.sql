-- Every raw row must reach the final tables exactly once.
with counts as (
    select
        (select count(*) from {{ source('raw', 'transactions') }}) as raw_transactions,
        (select count(*) from {{ ref('fct_transactions') }}) as final_transactions,
        (select count(*) from {{ ref('transaction_labels') }}) as labelled_transactions,
        (select count(*) from {{ source('raw', 'accounts') }}) as raw_accounts,
        (select count(*) from {{ ref('dim_accounts') }}) as final_accounts
)

select *
from counts
where raw_transactions <> final_transactions
    or raw_transactions <> labelled_transactions
    or raw_accounts <> final_accounts
