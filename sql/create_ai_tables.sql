-- Result table of the complaint topic tagging (Part 2). Created empty, so Gold can be built before
-- the tagging is ready. No foreign key to silver.reviews: it would block the reload in load_silver.py.
CREATE SCHEMA IF NOT EXISTS silver;

CREATE TABLE IF NOT EXISTS silver.review_complaints (
    review_key   text NOT NULL,            -- from silver.reviews
    topic_code   text NOT NULL,            -- from kedaibuku_dbt/seeds/complaint_topics.csv
    confidence   numeric(5,4) CHECK (confidence BETWEEN 0 AND 1),
    PRIMARY KEY (review_key, topic_code)
);

CREATE TABLE IF NOT EXISTS silver.review_embeddings (
    review_key TEXT PRIMARY KEY,
    embedding VECTOR(384) NOT NULL,
    model_name TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
