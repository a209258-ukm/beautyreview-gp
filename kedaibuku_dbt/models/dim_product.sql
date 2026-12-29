-- One row per Ulta product page
select
    product_id,
    product_name,
    brand,
    category,
    price_usd,
    case
        when price_usd < 10 then 'Under $10'
        when price_usd < 25 then '$10 to $24.99'
        when price_usd < 50 then '$25 to $49.99'
        else '$50 and above'
    end                     as price_band
from {{ source('silver', 'products') }}
