-- Silver tables. Created once and then refilled, so permissions survive every pipeline run.
-- The constraints are a second safety net: the database itself rejects invalid rows.
CREATE SCHEMA IF NOT EXISTS silver;

CREATE TABLE IF NOT EXISTS silver.products (
    product_id          text PRIMARY KEY,
    product_name        text NOT NULL,
    brand               text NOT NULL,
    brand_was_repaired  boolean NOT NULL,
    category            text NOT NULL,
    price_usd           numeric(8,2) NOT NULL CHECK (price_usd > 0),
    ulta_review_count   integer CHECK (ulta_review_count >= 0),
    ulta_average_rating numeric(3,2) CHECK (ulta_average_rating BETWEEN 1 AND 5),
    product_link        text NOT NULL
);

CREATE TABLE IF NOT EXISTS silver.reviews (
    review_key          text PRIMARY KEY,          -- product_id + review_id
    review_id           text NOT NULL,             -- can repeat: Ulta shares reviews between sizes
    product_id          text NOT NULL REFERENCES silver.products (product_id),
    review_date         date NOT NULL,
    rating              smallint NOT NULL CHECK (rating BETWEEN 1 AND 5),
    is_negative         boolean NOT NULL,
    headline            text,
    comments            text,
    has_text            boolean NOT NULL,
    is_verified_buyer   boolean NOT NULL,
    helpful_votes       integer NOT NULL,
    not_helpful_votes   integer NOT NULL,
    CHECK (is_negative = (rating <= 2))
);

CREATE TABLE IF NOT EXISTS silver.product_barcodes (
    product_id          text NOT NULL REFERENCES silver.products (product_id),
    barcode             text NOT NULL,
    PRIMARY KEY (product_id, barcode)
);
