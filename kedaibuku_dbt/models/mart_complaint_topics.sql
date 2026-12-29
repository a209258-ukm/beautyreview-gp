-- Dashboard: which complaint topics are most frequent overall?
-- Counts each review once, even when Ulta shows it on several product sizes.
select
    t.topic_code,
    t.topic_name,
    count(distinct c.review_id)     as complaint_reviews,
    count(distinct c.product_id)    as products_affected
from {{ ref('fact_review_complaint') }} c
join {{ ref('dim_complaint_topic') }} t using (topic_code)
group by t.topic_code, t.topic_name
