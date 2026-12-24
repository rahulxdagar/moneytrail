-- Training must end before validation starts, and validation before the test period.
with bounds as (
    select l.split, min(t.transacted_at) as first_at, max(t.transacted_at) as last_at
    from {{ ref('transaction_labels') }} as l
    inner join {{ ref('fct_transactions') }} as t on l.transaction_id = t.transaction_id
    group by l.split
)

select a.split as earlier, b.split as later
from bounds as a
inner join bounds as b
    on (a.split = 'train' and b.split in ('validation', 'test'))
    or (a.split = 'validation' and b.split = 'test')
where a.last_at >= b.first_at
