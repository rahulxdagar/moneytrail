-- Within the same minute and payment format, laundering transactions should not have lower or higher
-- IDs than the rest. An average position of 0.5 means no hint. The raw file order gives 0.28.
with positions as (
    select
        l.is_laundering,
        percent_rank() over (
            partition by t.transacted_at, t.payment_format order by t.transaction_id
        ) as position_in_minute,
        count(*) over (partition by t.transacted_at, t.payment_format) as group_size
    from {{ ref('fct_transactions') }} as t
    inner join {{ ref('transaction_labels') }} as l on t.transaction_id = l.transaction_id
)

select avg(position_in_minute) as average_position
from positions
where is_laundering and group_size >= 20
having avg(position_in_minute) not between 0.47 and 0.53
