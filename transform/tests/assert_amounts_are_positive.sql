select transaction_id, amount_paid, amount_received
from {{ ref('fct_transactions') }}
where amount_paid <= 0 or amount_received <= 0
