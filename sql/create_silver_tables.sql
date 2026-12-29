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

-- Open Beauty Facts. Join to Ulta products through silver.product_barcodes (barcode).
CREATE TABLE IF NOT EXISTS silver.obf_products (
    barcode             text PRIMARY KEY CHECK (barcode ~ '^[0-9]{13,14}$'),
    product_name        text,
    brand               text,
    categories          text,
    ingredients_text    text,
    labels              text,
    quantity            text,
    has_ingredients     boolean NOT NULL,
    in_ulta_catalogue   boolean NOT NULL,          -- barcode also appears in product_barcodes
    source_file         text NOT NULL
);

-- People pack. No names, emails, phone numbers, MyKad numbers or original person IDs.
CREATE TABLE IF NOT EXISTS silver.people (
    person_key          text PRIMARY KEY,          -- salted hash of person_id
    state               text NOT NULL,
    district            text NOT NULL,
    age_group           text NOT NULL CHECK (age_group IN ('<25', '25-34', '35-44', '45-54', '55+', 'Unknown')),
    signup_month        date NOT NULL
);

CREATE TABLE IF NOT EXISTS silver.interactions (
    interaction_id      text PRIMARY KEY,
    person_key          text NOT NULL REFERENCES silver.people (person_key),
    interaction_date    date NOT NULL,
    interaction_month   date NOT NULL,
    state               text NOT NULL,
    district            text NOT NULL,
    interaction_type    text NOT NULL CHECK (interaction_type IN
                        ('transaction', 'complaint', 'enquiry', 'feedback', 'service_request')),
    customer_action     text NOT NULL,             -- what the type means in this project
    channel             text NOT NULL,
    amount_myr          numeric(10,2),             -- filled for purchases only
    notes               text,
    CHECK ((interaction_type = 'transaction') = (amount_myr IS NOT NULL))
);
