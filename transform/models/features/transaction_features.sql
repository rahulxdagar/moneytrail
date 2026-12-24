-- One row per transaction with everything the risk model may use.
-- Left out on purpose: account and bank IDs (the model would memorise them) and the date
-- (after 10 September almost everything is laundering, so the date would give away the answer).
select
    t.transaction_id,

    -- Basic features: the payment on its own.
    cast(t.amount_usd as double) as amount_usd,
    cast(t.amount_paid as double) as amount_paid,
    t.payment_format,
    t.paid_currency,
    t.received_currency,
    hour(t.transacted_at) as hour_of_day,
    t.is_self_transfer,
    split_part(t.from_account_id, '-', 1) = split_part(t.to_account_id, '-', 1) as is_same_bank,

    -- Network features: what the two accounts were doing before it. Empty for self transfers.
    p.earlier_payments_to_receiver_72h,
    p.payments_back_from_receiver_72h,
    {% for side in ['sender', 'receiver'] %}
    {{ side }}.minutes_since_previous as {{ side }}_minutes_since_previous,
    {% for hours in [24, 72] %}
    {% for feature in [
        'sent', 'received', 'receivers', 'senders', 'usd_sent', 'usd_received',
        'largest_sent', 'largest_received', 'receivers_same_format', 'senders_same_format',
        'usd_sent_same_format', 'usd_received_same_format'
    ] %}
    {{ side }}.{{ feature }}_{{ hours }}h as {{ side }}_{{ feature }}_{{ hours }}h,
    {% endfor %}
    {% endfor %}
    {% endfor %}

from {{ ref('fct_transactions') }} as t
left join {{ ref('int_pair_history') }} as p on t.transaction_id = p.transaction_id
left join {{ ref('int_account_windows') }} as sender
    on t.transaction_id = sender.transaction_id and sender.direction = 'sent'
left join {{ ref('int_account_windows') }} as receiver
    on t.transaction_id = receiver.transaction_id and receiver.direction = 'received'
