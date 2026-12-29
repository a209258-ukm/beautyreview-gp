-- The dashboard login can read all of Gold, so no personal column may appear there (PDPA 2010).
select table_name, column_name
from information_schema.columns
where table_schema = '{{ target.schema }}'
  and column_name in ('nickname', 'location', 'full_name', 'email', 'phone', 'mykad',
                      'person_id', 'district', 'comments', 'headline', 'notes')
