-- Customers from the people pack. District is left out: with state and age it could point to one person.
select person_key, state, age_group, signup_month
from {{ source('silver', 'people') }}
