select
    account_id,
    account_number,
    bank_id,
    bank_name,
    owner_id,
    owner_name,
    owner_type
from {{ ref('stg_accounts') }}
