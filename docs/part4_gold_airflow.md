# Part 4: Gold layer and Airflow

## Run it

Needs a `.env` with `PII_SALT`, `ENGINEER_DB_PASSWORD` and `DASHBOARD_DB_PASSWORD` set (see `docs/part3_silver.md`).

```bash
docker compose up -d --build            # PostgreSQL, object storage and Airflow
```

Only the Gold layer, without Airflow:

```bash
python src/load_silver.py
python src/load_gold.py                 # builds the Gold tables and runs every dbt test
```

Airflow opens on port 8080. The user is `admin`. Show the password with:

```bash
docker compose exec airflow cat /opt/airflow/standalone_admin_password.txt
```

Open `beautyreview_pipeline`, switch it on, and press the play button. It also runs every day at 6 am
Malaysia time, as long as the Codespace is running.

## Tables

| Table | Type | One row per |
|---|---|---|
| `gold.fact_review` | Fact | written review per product (`review_key`) |
| `gold.fact_review_complaint` | Fact | negative review and complaint topic |
| `gold.fact_interaction` | Fact | interaction in the people pack |
| `gold.dim_product` | Dimension | product |
| `gold.dim_date` | Dimension | day |
| `gold.dim_complaint_topic` | Dimension | complaint topic |
| `gold.dim_person` | Dimension | person in the people pack |
| `gold.mart_product_negative_reviews` | Dashboard | product |
| `gold.mart_product_complaints` | Dashboard | product and complaint topic |
| `gold.mart_complaint_topics` | Dashboard | complaint topic |

Ulta shows one review on several sizes of a product, so `review_id` can repeat. Use
`COUNT(DISTINCT review_id)` for a total across products.

## For Part 2 (AI)

`scripts/complaint_tagging.py` must write to `silver.review_complaints`:

| Column | Meaning |
|---|---|
| `review_key` | from `silver.reviews` |
| `topic_code` | one of the codes in `kedaibuku_dbt/seeds/complaint_topics.csv` |
| `confidence` | 0 to 1 |

A review can have several topics, one row each. Empty the table at the start of the script, so a second run
does not add the same rows again. An unknown `topic_code` fails a dbt test.

While `generate_embeddings.py` and `complaint_tagging.py` are empty files, Airflow shows them as skipped.
When they are ready, remove the `# ` in the last part of `Dockerfile` and run `docker compose up -d --build`.
That part has not been tested yet.

## For Part 1 (dashboard)

```sql
-- Products with the highest share of negative reviews
SELECT product_name, brand, negative_pct, negative_reviews, total_reviews
FROM gold.mart_product_negative_reviews
WHERE has_enough_reviews ORDER BY negative_pct DESC LIMIT 10;

-- Most frequent complaints
SELECT topic_name, complaint_reviews FROM gold.mart_complaint_topics ORDER BY complaint_reviews DESC;
```

## For Part 3 (Silver)

- The people pack must be in `data/raw/people_pack/`. Without it, Airflow skips that step.
