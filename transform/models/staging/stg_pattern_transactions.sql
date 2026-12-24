select
    cast(scheme_number as integer) as scheme_id,
    lower(replace(scheme_type, '-', '_')) as scheme_type,
    cast(strptime(transacted_at, '%Y/%m/%d %H:%M') as timestamp) as transacted_at,
    {{ account_id('from_bank', 'from_account') }} as from_account_id,
    {{ account_id('to_bank', 'to_account') }} as to_account_id,
    cast(amount_paid as decimal(20, 6)) as amount_paid,
    paid_currency,
    cast(amount_received as decimal(20, 6)) as amount_received,
    received_currency,
    payment_format
from {{ source('raw', 'pattern_transactions') }}
