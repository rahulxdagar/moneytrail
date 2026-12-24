-- The raw file has no transaction ID, so we make one: T0000001, T0000002, ... in time order.
--
-- Do not use the row number of the raw file. Within the same minute it lists laundering
-- transactions earlier than chance, so an ID based on it would hint at the answer.
-- Ties are ordered by a hash of the transaction instead. source_row only separates the
-- 9 pairs of transactions that are identical in every column.
select
    'T' || lpad(cast(row_number() over (
        order by
            transacted_at,
            md5(concat_ws(
                '|', from_account_id, to_account_id, amount_paid, paid_currency,
                amount_received, received_currency, payment_format
            )),
            source_row
    ) as varchar), 7, '0') as transaction_id,
    *
from {{ ref('stg_transactions') }}
