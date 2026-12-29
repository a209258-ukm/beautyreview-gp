-- One row per day, from the first review to the last review or customer interaction
with all_dates as (
    select review_date as d from {{ source('silver', 'reviews') }}
    union all
    select interaction_date from {{ source('silver', 'interactions') }}
),
bounds as (
    select min(d) as first_day, max(d) as last_day from all_dates
)
select
    to_char(d, 'YYYYMMDD')::int         as date_key,
    d::date                             as full_date,
    extract(year from d)::int           as year,
    extract(quarter from d)::int        as quarter,
    extract(month from d)::int          as month,
    to_char(d, 'Mon')                   as month_name,
    extract(isodow from d)::int         as day_of_week,
    extract(isodow from d) in (6, 7)    as is_weekend
from bounds, generate_series(first_day, last_day, interval '1 day') as d
