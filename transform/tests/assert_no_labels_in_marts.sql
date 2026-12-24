-- The agent reads the marts schema, so no column there may give away the answer.
-- depends_on: {{ ref('fct_transactions') }}, {{ ref('dim_accounts') }}, {{ ref('dim_currencies') }}
select table_name, column_name
from information_schema.columns
where table_schema = 'marts'
    and (
        lower(column_name) like '%launder%'
        or lower(column_name) like '%scheme%'
        or lower(column_name) like '%pattern%'
        or lower(column_name) like '%split%'
        or lower(column_name) like '%main_period%'
        or lower(column_name) like '%source_row%'
    )
