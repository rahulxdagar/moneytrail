-- The answers. The agent must never be able to read this table.
select
    t.transaction_id,
    t.is_laundering,
    p.scheme_id,
    p.scheme_type,
    case
        when t.transacted_at < cast('{{ var("validation_start") }}' as timestamp) then 'train'
        when t.transacted_at < cast('{{ var("test_start") }}' as timestamp) then 'validation'
        else 'test'
    end as split,
    t.transacted_at >= cast('{{ var("main_period_end") }}' as timestamp) as is_after_main_period
from {{ ref('int_transactions_with_id') }} as t
left join {{ ref('stg_pattern_transactions') }} as p
    on t.is_laundering
    and t.transacted_at = p.transacted_at
    and t.from_account_id = p.from_account_id
    and t.to_account_id = p.to_account_id
    and t.amount_paid = p.amount_paid
    and t.paid_currency = p.paid_currency
    and t.amount_received = p.amount_received
    and t.received_currency = p.received_currency
    and t.payment_format = p.payment_format
