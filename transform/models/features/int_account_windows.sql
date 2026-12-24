-- For every payment: what had the account been doing in the 24 and 72 hours before it?
--
-- The windows end at the minute of the payment itself, so nothing later is ever used.
-- "same_format" counts only payments of the same type, for example ACH.
select
    transaction_id,
    direction,

    {% for hours in [24, 72] %}
    count(*) filter (where direction = 'sent') over last_{{ hours }}h as sent_{{ hours }}h,
    count(*) filter (where direction = 'received') over last_{{ hours }}h as received_{{ hours }}h,
    -- Fan-out and fan-in: how many different accounts it paid, and was paid by.
    count(distinct case when direction = 'sent' then other_account_id end)
        over last_{{ hours }}h as receivers_{{ hours }}h,
    count(distinct case when direction = 'received' then other_account_id end)
        over last_{{ hours }}h as senders_{{ hours }}h,
    cast(sum(amount_usd) filter (where direction = 'sent') over last_{{ hours }}h as double)
        as usd_sent_{{ hours }}h,
    cast(sum(amount_usd) filter (where direction = 'received') over last_{{ hours }}h as double)
        as usd_received_{{ hours }}h,
    cast(max(amount_usd) filter (where direction = 'sent') over last_{{ hours }}h as double)
        as largest_sent_{{ hours }}h,
    cast(max(amount_usd) filter (where direction = 'received') over last_{{ hours }}h as double)
        as largest_received_{{ hours }}h,
    count(distinct case when direction = 'sent' then other_account_id end)
        over same_format_{{ hours }}h as receivers_same_format_{{ hours }}h,
    count(distinct case when direction = 'received' then other_account_id end)
        over same_format_{{ hours }}h as senders_same_format_{{ hours }}h,
    cast(sum(amount_usd) filter (where direction = 'sent') over same_format_{{ hours }}h as double)
        as usd_sent_same_format_{{ hours }}h,
    cast(sum(amount_usd) filter (where direction = 'received') over same_format_{{ hours }}h as double)
        as usd_received_same_format_{{ hours }}h,
    {% endfor %}

    date_diff(
        'minute',
        lag(transacted_at) over (partition by account_id order by transacted_at, transaction_id),
        transacted_at
    ) as minutes_since_previous

from {{ ref('int_account_activity') }}
window
    {% for hours in [24, 72] %}
    last_{{ hours }}h as (
        partition by account_id
        order by transacted_at
        range between interval {{ hours }} hours preceding and current row
    ),
    same_format_{{ hours }}h as (
        partition by account_id, payment_format
        order by transacted_at
        range between interval {{ hours }} hours preceding and current row
    ){{ "," if not loop.last }}
    {% endfor %}
