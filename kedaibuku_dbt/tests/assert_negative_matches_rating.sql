-- A review is negative when it has 1 or 2 stars, and only then.
select review_key, rating, is_negative
from {{ ref('fact_review') }}
where is_negative <> (rating <= 2)
