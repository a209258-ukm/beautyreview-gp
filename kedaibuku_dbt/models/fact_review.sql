-- Grain: one written review per product.
-- Ulta shows one review on several sizes of a product, so review_id can repeat.
-- Count review_key for one product. Count distinct review_id for a total across products.
select
    review_key,
    review_id,
    product_id,
    to_char(review_date, 'YYYYMMDD')::int   as date_key,
    rating::int                             as rating,
    is_negative,
    is_verified_buyer,
    helpful_votes
from {{ source('silver', 'reviews') }}
