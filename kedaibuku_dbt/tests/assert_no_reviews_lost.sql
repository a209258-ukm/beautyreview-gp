-- Gold must hold exactly as many reviews as Silver, and at least one.
select s.n as silver_rows, g.n as gold_rows
from (select count(*) as n from {{ source('silver', 'reviews') }}) s,
     (select count(*) as n from {{ ref('fact_review') }}) g
where s.n <> g.n or g.n = 0
