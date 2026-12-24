-- Two rows per payment: one for the account that sent it and one for the account that received it.
-- This lets us ask "what has this account been doing?" in both directions at once.
-- Transfers from an account to itself are left out, because no money moves to anyone else.
select
    transaction_id,
    transacted_at,
    from_account_id as account_id,
    to_account_id as other_account_id,
    'sent' as direction,
    amount_usd,
    payment_format
from {{ ref('fct_transactions') }}
where not is_self_transfer

union all

select
    transaction_id,
    transacted_at,
    to_account_id as account_id,
    from_account_id as other_account_id,
    'received' as direction,
    amount_usd,
    payment_format
from {{ ref('fct_transactions') }}
where not is_self_transfer
