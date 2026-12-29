# Part 3: Silver layer and governance

## Run it

From the project root, with PostgreSQL running:

```bash
cp .env.example .env                    # first time only, then change the passwords
python src/profile_bronze.py            # writes docs/bronze_profile.csv and docs/bronze_issues.csv
python src/transform_silver.py          # Bronze -> Silver Parquet, with quality checks
python scripts/extract_obf_api.py       # Part 2: downloads the API data to Bronze
python src/transform_obf.py             # Open Beauty Facts -> Silver Parquet
python src/transform_people.py          # people pack -> Silver Parquet
python src/load_silver.py               # Silver Parquet -> PostgreSQL
python src/apply_governance.py          # roles and logins

python tests/test_quality_gate.py       # proves bad data stops the pipeline
python tests/test_obf.py                # proves the API cleaning works and stops on bad data
python tests/test_people_pack.py        # proves the people pack cleaning works, using made-up people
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
| `silver.obf_products` | Open Beauty Facts barcode | depends on the API run |
| `silver.people` | person in the people pack (`person_key`) | 600 |
| `silver.interactions` | interaction in the people pack | 4,000 |

Ulta shares some reviews between sizes of a product, so `review_id` can repeat.
Use `review_key` as the key, and `COUNT(DISTINCT review_id)` for a total across products.

Join the API data to Ulta products by barcode:

```sql
SELECT b.product_id, o.ingredients_text
FROM silver.product_barcodes b
JOIN silver.obf_products o USING (barcode);
```

If the API data or people pack has not been processed yet, `load_silver.py` prints a note and loads the other tables.

## People pack

- Put `people.csv` and `interactions.csv` in `data/raw/people_pack/`. **Never commit them**: that folder must be in `.gitignore`.
- Set your own `PII_SALT` in `.env`. `transform_people.py` refuses to run with the example value.
- Keep the same salt afterwards. A new salt changes every `person_key`.
- `docs/people_pack_issues.csv` lists the problems found, as counts only.

## For Part 1 (Bronze, dashboard)

- Log the dashboard in as `dashboard_user` with `DASHBOARD_DB_PASSWORD`, not `PG_USER`.
  It can only read Gold, so requirement 7 is enforced by the database.
- `.env.example` has `S3_ENDPOINT=http://localhost:9000`, but `docker-compose.yml` publishes port **9100**.
- `scripts/upload_to_bronze.py` stops if the bucket does not exist yet. It also uploads only the two Kaggle files:
  run `python scripts/upload_other_bronze.py` for the API files and the people pack.

## For Part 2 (AI)

- Embed `silver.reviews.comments` where `has_text` is true (25,808 rows). Detected personal data is already redacted.
- Store embeddings in the `silver` schema, keyed by `review_key`. Anything in `gold` can be read by the dashboard login.
- Do not add a foreign key to `silver.reviews`: it would block the reload in `load_silver.py`.
- `silver.product_barcodes` can match Open Beauty Facts by barcode (its `code` field), which is safer than matching names.

- `extract_obf_api.py` prints an error but still finishes normally when the API fails, so Airflow would neither
  retry nor stop. Re-raise the error (`raise`) inside both `except` blocks.
- A general search for "makeup" may return few products that Ulta sells. Asking for the barcodes in
  `silver.product_barcodes` is more useful: `/api/v2/search?code=<barcode>,<barcode>,...&page_size=100`,
  100 at a time. Search is limited to 10 requests a minute. Keep the same file names and `products` list.

## For Part 4 (Gold, Airflow)

- `transform_silver.run()` keeps the name the DAG already calls. Task order:
  `[transform_silver, extract_obf] >> transform_obf`, then `[transform_obf, transform_people] >> load_silver >> embeddings and tagging >> dbt`. Run `apply_governance` once, before the first dbt run.
- Failed checks raise `DataQualityError`, so Airflow marks the task failed and later tasks do not run.
- Grants survive dbt rebuilds, as long as dbt connects as `PG_USER`.
- `silver.people` and `silver.interactions` can become `dim_person` and `fact_interactions`.
  `interactions.state` is where to join a location dimension.
- The pack cannot be joined to reviews by place or exact month: reviews are from the US and end in July 2024, while
  the pack is from Malaysia and starts in January 2025. Compare them side by side, for example the share of complaints
  and the share of negative reviews, through a shared date dimension.
- Rank products by the **share** of negative reviews, not the count. The dataset holds at most about 25 written
  reviews per product, so counts cannot show which product has the most complaints overall.
- `load_gold.py`, the dbt models and `embed_reviews.py` still use the lab's KedaiBuku tables.
