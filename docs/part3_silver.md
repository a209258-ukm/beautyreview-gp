# Part 3: Silver layer and governance

## Run it

From the project root, with PostgreSQL running:

```bash
cp .env.example .env                    # first time only, then change the passwords
python src/profile_bronze.py            # writes docs/bronze_profile.csv and docs/bronze_issues.csv
python src/transform_silver.py          # Bronze -> Silver Parquet, with quality checks
python src/load_silver.py               # Silver Parquet -> PostgreSQL
python src/apply_governance.py          # roles and logins

python tests/test_quality_gate.py       # proves bad data stops the pipeline
python tests/test_access_control.py     # proves each role's permissions
```

If you already have a `.env`, add `ENGINEER_DB_PASSWORD` and `DASHBOARD_DB_PASSWORD` to it.

Set `BRONZE_SOURCE=s3` in `.env` to read Bronze from object storage instead of `data/lake/bronze/`.

## Tables

| Table | One row per | Rows |
|---|---|---|
| `silver.products` | Ulta product page (`product_id`) | 1,268 |
| `silver.reviews` | written review per product (`review_key`) | 25,827 |
| `silver.product_barcodes` | product and barcode | 1,629 |

Ulta shares some reviews between sizes of a product, so `review_id` can repeat.
Use `review_key` as the key, and `COUNT(DISTINCT review_id)` for a total across products.

## For Part 1 (Bronze, dashboard)

- Log the dashboard in as `dashboard_user` with `DASHBOARD_DB_PASSWORD`, not `PG_USER`.
  It can only read Gold, so requirement 7 is enforced by the database.
- `.env.example` has `S3_ENDPOINT=http://localhost:9000`, but `docker-compose.yml` publishes port **9100**.
- `scripts/upload_to_bronze.py` stops if the bucket does not exist yet.

## For Part 2 (AI)

- Embed `silver.reviews.comments` where `has_text` is true (25,808 rows). Detected personal data is already redacted.
- Store embeddings in the `silver` schema, keyed by `review_key`. Anything in `gold` can be read by the dashboard login.
- Do not add a foreign key to `silver.reviews`: it would block the reload in `load_silver.py`.
- `silver.product_barcodes` can match Open Beauty Facts by barcode (its `code` field), which is safer than matching names.

## For Part 4 (Gold, Airflow)

- `transform_silver.run()` keeps the name the DAG already calls. Task order:
  `transform_silver >> load_silver >> embeddings and tagging >> dbt`. Run `apply_governance` once, before the first dbt run.
- Failed checks raise `DataQualityError`, so Airflow marks the task failed and later tasks do not run.
- Grants survive dbt rebuilds, as long as dbt connects as `PG_USER`.
- Rank products by the **share** of negative reviews, not the count. The dataset holds at most about 25 written
  reviews per product, so counts cannot show which product has the most complaints overall.
- `load_gold.py`, the dbt models and `embed_reviews.py` still use the lab's KedaiBuku tables.
