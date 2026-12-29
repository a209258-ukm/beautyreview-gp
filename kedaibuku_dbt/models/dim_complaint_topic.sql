-- One row per complaint topic. The list is kept in seeds/complaint_topics.csv
select topic_code, topic_name, description
from {{ ref('complaint_topics') }}
