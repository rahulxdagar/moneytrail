-- Recalculate three features for about 450 payments in a slow but obvious way, using only
-- payments that had already happened, and compare. Any use of the future would show up here.
with sample as (
    select *
    from {{ ref('fct_transactions') }}
    where not is_self_transfer and cast(right(transaction_id, 4) as integer) = 4321
),

fan_out as (
    select s.transaction_id, count(distinct past.to_account_id) as receivers, sum(past.amount_usd) as usd_sent
    from sample as s
    inner join {{ ref('fct_transactions') }} as past
        on s.from_account_id = past.from_account_id
        and not past.is_self_transfer
        and past.transacted_at between s.transacted_at - interval 72 hours and s.transacted_at
    group by s.transaction_id
),

fan_in as (
    select s.transaction_id, count(distinct past.from_account_id) as senders
    from sample as s
    inner join {{ ref('fct_transactions') }} as past
        on s.to_account_id = past.to_account_id
        and not past.is_self_transfer
        and past.transacted_at between s.transacted_at - interval 24 hours and s.transacted_at
    group by s.transaction_id
)

select f.transaction_id
from {{ ref('transaction_features') }} as f
inner join fan_out on f.transaction_id = fan_out.transaction_id
inner join fan_in on f.transaction_id = fan_in.transaction_id
where f.sender_receivers_72h <> fan_out.receivers
    or abs(f.sender_usd_sent_72h - cast(fan_out.usd_sent as double)) > 0.01
    or f.receiver_senders_24h <> fan_in.senders
