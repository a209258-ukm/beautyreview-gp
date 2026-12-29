-- Dashboard: which complaint topics does each product receive, and how often?
select
    p.product_id,
    p.product_name,
    p.brand,
    p.category,
    t.topic_code,
    t.topic_name,
    count(*)    as complaint_reviews
from {{ ref('fact_review_complaint') }} c
join {{ ref('dim_product') }} p using (product_id)
join {{ ref('dim_complaint_topic') }} t using (topic_code)
group by p.product_id, p.product_name, p.brand, p.category, t.topic_code, t.topic_name
