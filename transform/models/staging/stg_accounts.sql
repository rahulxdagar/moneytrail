select
    {{ account_id('bank_id', 'account_number') }} as account_id,
    account_number,
    bank_id,
    bank_name,
    entity_id as owner_id,
    entity_name as owner_name,
    -- "Corporation #33520" -> "Corporation"
    trim(split_part(entity_name, '#', 1)) as owner_type
from {{ source('raw', 'accounts') }}
