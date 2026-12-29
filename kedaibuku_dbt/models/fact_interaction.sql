-- Grain: one interaction from the people pack. The free-text notes stay in Silver.
select
    interaction_id,
    person_key,
    to_char(interaction_date, 'YYYYMMDD')::int  as date_key,
    interaction_type,
    customer_action,
    channel,
    amount_myr
from {{ source('silver', 'interactions') }}
