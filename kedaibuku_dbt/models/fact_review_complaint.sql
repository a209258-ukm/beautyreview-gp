-- Grain: one negative review and one complaint topic. A review can have several topics.
select
    c.review_key || '_' || c.topic_code     as review_complaint_key,
    r.review_key,
    r.review_id,
    r.product_id,
    r.date_key,
    c.topic_code,
    c.confidence
from {{ source('silver', 'review_complaints') }} c
join {{ ref('fact_review') }} r on r.review_key = c.review_key
where r.is_negative
