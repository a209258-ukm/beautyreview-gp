-- Only a warning: the complaint tables stay empty until Part 2's topic tagging has run.
{{ config(severity='warn') }}
select 1 as no_topics
where not exists (select 1 from {{ ref('fact_review_complaint') }})
