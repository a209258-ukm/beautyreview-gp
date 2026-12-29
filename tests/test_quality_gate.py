"""Break the data on purpose and prove the pipeline stops. Screenshot this for the report.

Run from the project root:  python tests/test_quality_gate.py
Nothing is written: the damage is done to copies in memory.
"""
import sys

sys.path.insert(0, "src")

import transform_silver as ts                      # noqa: E402
from bronze import read_bronze                     # noqa: E402
from quality import DataQualityError               # noqa: E402

raw_products, raw_reviews = read_bronze("makeup_products.csv"), read_bronze("makeup_reviews.csv")
products = ts.clean_products(raw_products)
reviews, _, _ = ts.clean_reviews(raw_reviews, products)


def damage(df, col, value, rows=1):
    bad = df.copy()
    bad.loc[bad.index[:rows], col] = value
    return bad


def half_missing():
    ts.clean_reviews(raw_reviews[raw_reviews["type"] != "pure_text"], products)


text_rows = raw_reviews["type"] == "pure_text"
bad_ratings = raw_reviews.copy()
bad_ratings.loc[text_rows & (bad_ratings["review_id"].str[-1] == "1"), "rating"] = "9"

CASES = [
    ("a column disappears from the source", lambda: ts.clean_products(raw_products.drop(columns="price"))),
    ("the source has no written reviews", half_missing),
    ("about 10% of ratings are 9 stars", lambda: ts.clean_reviews(bad_ratings, products)),
    ("a product price is 0", lambda: ts.validate_products(damage(products, "price_usd", 0))),
    ("two products share an ID", lambda: ts.validate_products(
        damage(products, "product_id", products["product_id"].iloc[0], rows=2))),
    ("a review points to an unknown product", lambda: ts.validate_reviews(
        damage(reviews, "product_id", "does-not-exist"), products)),
    ("a nickname column reaches Silver", lambda: ts.validate_reviews(reviews.assign(nickname="Jess"), products)),
    ("an email address is left in a comment", lambda: ts.validate_reviews(
        damage(reviews, "comments", "write to me at jess@example.com"), products)),
    ("a phone number is left in a comment", lambda: ts.validate_reviews(
        damage(reviews, "comments", "call me on 012-3456789"), products)),
]

ts.validate_products(products)
ts.validate_reviews(reviews, products)
print("PASS  clean data is accepted")
failed = 0
for name, action in CASES:
    try:
        action()
        failed += 1
        print(f"FAIL  {name}: the pipeline did NOT stop")
    except DataQualityError as error:
        print(f"PASS  {name}\n      stopped with: {error}")

assert ts.redact_text("mail a@b.com or 012-3456789, @jess_x. My name is Jess") == \
    "mail [EMAIL] or [PHONE], [HANDLE] My name is [NAME]"
print("PASS  redaction removes an email, phone number, handle and stated name")
print(f"\n{len(CASES) + 2 - failed} of {len(CASES) + 2} checks passed")
sys.exit(1 if failed else 0)
