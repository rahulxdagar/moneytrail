select
    t.transaction_id,
    t.transacted_at,
    t.from_account_id,
    t.to_account_id,
    t.amount_paid,
    t.paid_currency,
    t.amount_received,
    t.received_currency,
    cast(t.amount_paid * r.usd_rate as decimal(20, 2)) as amount_usd,
    t.payment_format,
    t.from_account_id = t.to_account_id as is_self_transfer,
    t.paid_currency <> t.received_currency as is_currency_exchange
from {{ ref('int_transactions_with_id') }} as t
left join {{ ref('int_usd_rates') }} as r on t.paid_currency = r.currency
