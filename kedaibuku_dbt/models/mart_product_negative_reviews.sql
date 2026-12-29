-- Dashboard: which products receive the most negative feedback?
-- Rank by negative_pct where has_enough_reviews. The dataset holds only a sample of
-- reviews per product, so the count alone would be misleading.
select
    p.product_id,
    p.product_name,
    p.brand,
    p.category,
    p.price_usd,
    count(*)                                                        as total_reviews,
    count(*) filter (where r.is_negative)                           as negative_reviews,
    round(100.0 * count(*) filter (where r.is_negative) / count(*), 1)  as negative_pct,
    round(avg(r.rating), 2)                                         as avg_rating,
    count(*) >= {{ var('min_reviews_for_ranking') }}                as has_enough_reviews
from {{ ref('fact_review') }} r
join {{ ref('dim_product') }} p using (product_id)
group by p.product_id, p.product_name, p.brand, p.category, p.price_usd
