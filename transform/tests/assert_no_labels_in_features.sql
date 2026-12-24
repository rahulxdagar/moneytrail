-- The risk model must not get the answers, the IDs of the accounts, or the date.
-- depends_on: {{ ref('transaction_features') }}
select column_name
from information_schema.columns
where table_schema = 'features' and table_name = 'transaction_features'
    and (
        lower(column_name) like '%launder%'
        or lower(column_name) like '%scheme%'
        or lower(column_name) like '%split%'
        or lower(column_name) like '%account_id%'
        or lower(column_name) like '%bank_id%'
        or lower(column_name) like '%transacted_at%'
        or lower(column_name) like '%main_period%'
    )
