-- Have these two accounts dealt with each other in the 72 hours before this payment?
select
    transaction_id,
    count(*) filter (where direction = 'sent') over last_72h - 1 as earlier_payments_to_receiver_72h,
    count(*) filter (where direction = 'received') over last_72h as payments_back_from_receiver_72h
from {{ ref('int_account_activity') }}
window last_72h as (
    partition by account_id, other_account_id
    order by transacted_at
    range between interval 72 hours preceding and current row
)
qualify direction = 'sent'
