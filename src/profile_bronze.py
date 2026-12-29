"""Profile the raw Bronze files (requirement 2). Bronze is only read, never changed.

Run from the project root:  python src/profile_bronze.py
Writes docs/bronze_profile.csv (every column) and docs/bronze_issues.csv (problems found).
No personal values are written: the profile holds counts only.
"""
import pandas as pd

from bronze import read_bronze
from transform_silver import FAKE_BRANDS


def profile(df, table):
    blank = df.apply(lambda s: s.str.strip() == "")
    return pd.DataFrame({"table": table, "column": df.columns, "rows": len(df),
                         "missing": blank.sum().values,
                         "missing_pct": (blank.mean() * 100).round(1).values,
                         "unique_values": df.nunique().values})


def find_issues(p, r):
    text = r[r["type"] == "pure_text"]
    page_id = p["product_link"].str.extract(r"-([^-?/]+)(?:\?|$)")[0]
    once = text.drop_duplicates(["product_page_id", "review_id"])
    stars = p[[f"review_star_{i}" for i in range(1, 6)]].astype(int)
    total = stars.sum(axis=1)
    implied = (stars * [1, 2, 3, 4, 5]).sum(axis=1) / total.where(total > 0)
    wrong_stars = ((implied - p["average_rating"].astype(float)).abs() > 0.1).sum()
    rows = [
        ("reviews", "Photo/video rows, with no comment", len(r) - len(text), "Removed"),
        ("reviews", "Repeated copies of a written review", len(text) - len(once), "Removed, one kept"),
        ("reviews", "Rows whose product_link_id is not in products",
         (~r["product_link_id"].isin(p["product_link_id"])).sum(), "Matched on page ID, rest quarantined"),
        ("reviews", "updated_date is 1970-01-01 (placeholder)",
         r["updated_date"].str.startswith("1970").sum(), "Column dropped"),
        ("reviews", "Written reviews with HTML codes such as &amp;",
         once["comments"].str.contains(r"&\w+;").sum(), "Decoded"),
        ("reviews", "Written reviews with broken characters such as Ã©",
         once["comments"].str.contains("Ã|â€|Â").sum(), "Repaired"),
        ("reviews", "Rows with a nickname (personal data)", (r["nickname"] != "").sum(), "Column dropped"),
        ("reviews", "Rows with a location (personal data)", (r["location"] != "").sum(), "Column dropped"),
        ("products", "Same Ulta page listed more than once", page_id.duplicated().sum(), "Removed, one kept"),
        ("products", "Brand is missing or is button text", p["brand"].isin(FAKE_BRANDS).sum(),
         "Recovered from description"),
        ("products", "Category missing", (p["category"] == "").sum(), "Copied from duplicate, or Unknown"),
        ("products", "Star counts contradict average_rating", wrong_stars, "Star columns dropped"),
    ]
    return pd.DataFrame(rows, columns=["table", "issue", "rows_affected", "action_in_silver"])


def run():
    p, r = read_bronze("makeup_products.csv"), read_bronze("makeup_reviews.csv")
    pd.concat([profile(p, "products"), profile(r, "reviews")]).to_csv("docs/bronze_profile.csv", index=False)
    issues = find_issues(p, r)
    issues.to_csv("docs/bronze_issues.csv", index=False)
    print(issues.to_string(index=False))


if __name__ == "__main__":
    run()
