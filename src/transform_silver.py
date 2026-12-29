"""Bronze -> silver for the Ulta reviews platform: clean, validate, remove personal data.

Run from the project root:  python src/transform_silver.py

Output (data/lake/silver/):
    products.parquet            one row per Ulta product page
    reviews.parquet             one row per written review per product
    product_barcodes.parquet    product <-> barcode pairs, for matching Open Beauty Facts
    quarantine_reviews.parquet  IDs of rejected reviews and the reason
    quality_report.json         row counts at every step

Bad ROWS go to quarantine. A bad BATCH raises DataQualityError, which stops the
pipeline before any file is written, so the last good Silver data stays in place.
"""
import html
import json
import os
import re

import pandas as pd

from bronze import read_bronze
from quality import (assert_between, assert_columns_absent, assert_columns_present,
                     assert_foreign_key, assert_max_rate, assert_min_rows, assert_no_match,
                     assert_not_null, assert_unique)

SILVER = "data/lake/silver"

PRODUCT_COLS = ["product_link_id", "product_link", "category", "product_name", "brand", "price",
                "review_count", "average_rating", "description"]
REVIEW_COLS = ["review_id", "type", "product_page_id", "headline", "nickname", "created_date",
               "rating", "helpful_votes", "not_helpful_votes", "comments", "location", "gtin",
               "is_verified_buyer"]

# Personal data columns that must never reach Silver
PII_COLS = ["nickname", "location", "uri"]

# Button text the scraper saved in the brand column by mistake
FAKE_BRANDS = {"", "NA", "Ask A Question", "Find your shade", "Write A Review"}

# Comments that hold no information
EMPTY_COMMENTS = {"", "n/a", "na", "none", "none.", "null", "#error!"}

# ---------- personal data inside free text ----------
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<!\d)(?:(?:\+?1[-. ]?)?\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}"   # US
                      r"|(?:\+?60|0)1\d[- ]?\d{7,8})(?!\d)")                         # Malaysia
HANDLE_RE = re.compile(r"(?<![\w.@#])@[A-Za-z_][\w.]{2,}")
NAME_RE = re.compile(r"\b((?:[Mm]y name is|[Nn]amed)\s+)(?!\[)[A-Z][a-z]+")


def redact_text(text):
    text = EMAIL_RE.sub("[EMAIL]", text)
    text = PHONE_RE.sub("[PHONE]", text)
    text = HANDLE_RE.sub("[HANDLE]", text)
    return NAME_RE.sub(r"\1[NAME]", text)


# ---------- text repair ----------
def _latin_bytes(chunk):
    """Undo one round of UTF-8 text that was wrongly read as Windows-1252."""
    out = bytearray()
    for ch in chunk:
        try:
            out += ch.encode("cp1252")
        except UnicodeEncodeError:
            out += ch.encode("latin-1")      # raises again if the character cannot fit
    return out.decode("utf-8")


BROKEN_RE = re.compile(r"[\u0080-\u00ff\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6"
                       r"\u02dc\u2013-\u2026\u2030\u2039\u203a\u20ac\u2122]{2,}")


def fix_encoding(text):
    """'EstÃ©e' -> 'Estée'. Correct text is left alone because it fails to decode."""
    def repair(match):
        try:
            return _latin_bytes(match.group())
        except UnicodeError:
            return match.group()
    for _ in range(2):                       # some reviews were damaged twice
        text = BROKEN_RE.sub(repair, text)
    return text


def clean_text(text):
    text = html.unescape(fix_encoding(text))      # &amp; -> &
    text = text.replace("\ufffc", " ")            # leftover "object" symbol from pasted emoji
    return re.sub(r"\s+", " ", text).strip()


# ---------- products ----------
def recover_brand(description, product_name, known_brands):
    """The description reads '...each product image <Brand> <Product name> ... Item 123'."""
    found = re.search(r"to navigate each product image (.*?) Item \d", description)
    if not found:
        return "Unknown"
    text = re.sub(r"^try it ", "", found.group(1))
    if product_name in text:
        brand = text[:text.find(product_name)].strip()
        if brand:
            return brand
    for brand in sorted(known_brands, key=len, reverse=True):
        if text.startswith(brand + " "):
            return brand
    return "Unknown"


def clean_products(raw):
    assert_columns_present(raw, PRODUCT_COLS, "bronze.products")
    p = raw[PRODUCT_COLS].copy()

    # The scraper gave the same Ulta page several product_link_ids. The ID inside the
    # URL is the real product key, and reviews carry it too (product_page_id).
    p["product_id"] = p["product_link"].str.extract(r"-([^-?/]+)(?:\?|$)")[0]
    p["_order"] = p["product_link_id"].astype(int)
    p = p.sort_values("_order")

    category = p[p["category"].str.strip() != ""].groupby("product_id")["category"].first()
    p = p.drop_duplicates("product_id").copy()
    p["category"] = p["product_id"].map(category).fillna("Unknown")

    p["product_name"] = p["product_name"].map(clean_text)
    p["brand"] = p["brand"].map(clean_text)
    known = set(p["brand"]) - FAKE_BRANDS
    p["brand_was_repaired"] = p["brand"].isin(FAKE_BRANDS)
    p["brand"] = [recover_brand(clean_text(d), n, known) if bad else b
                  for d, n, b, bad in zip(p["description"], p["product_name"], p["brand"],
                                          p["brand_was_repaired"])]

    p["price_usd"] = pd.to_numeric(p["price"], errors="coerce")
    p["ulta_review_count"] = pd.to_numeric(p["review_count"], errors="coerce").astype("Int64")
    p["ulta_average_rating"] = pd.to_numeric(p["average_rating"], errors="coerce")
    p.loc[p["ulta_review_count"] == 0, "ulta_average_rating"] = float("nan")   # no reviews, no rating

    p = p[["product_id", "product_name", "brand", "brand_was_repaired", "category", "price_usd",
           "ulta_review_count", "ulta_average_rating", "product_link"]].reset_index(drop=True)
    validate_products(p)
    return p


def validate_products(p):
    assert_min_rows(p, 1000, "products")
    assert_not_null(p, "product_id", "products")
    assert_unique(p, "product_id", "products")
    assert_not_null(p, "product_name", "products")
    assert_between(p, "price_usd", 0.01, 500, "products")
    rated = p[p["ulta_average_rating"].notna()]
    assert_between(rated, "ulta_average_rating", 1, 5, "products")
    assert_max_rate(p["brand"].isin(FAKE_BRANDS | {"Unknown"}).sum(), len(p), 0.02,
                    "products.brand could not be identified")


# ---------- reviews ----------
def clean_reviews(raw, products):
    assert_columns_present(raw, REVIEW_COLS, "bronze.reviews")
    counts = {"bronze_rows": len(raw)}

    # 1. Photo and video rows repeat a review once per picture and never have a comment
    r = raw.loc[raw["type"] == "pure_text", REVIEW_COLS].copy()
    counts["removed_photo_video_rows"] = len(raw) - len(r)
    assert_min_rows(r, 20000, "bronze.reviews (written reviews)")

    # 2. The same review was scraped several times for the same product
    before = len(r)
    r["_helpful"] = pd.to_numeric(r["helpful_votes"], errors="coerce").fillna(0)
    r = r.sort_values("_helpful", ascending=False, kind="stable")      # keep the latest vote count
    r = r.drop_duplicates(["product_page_id", "review_id"])
    counts["removed_duplicate_rows"] = before - len(r)

    # 3. The same person posted the same long comment again under a new review_id
    before = len(r)
    r = r.sort_values(["created_date", "review_id"], kind="stable")
    repost = (r["comments"].str.len() > 40) & r.duplicated(["product_page_id", "nickname", "comments"])
    r = r[~repost].copy()
    counts["removed_reposts"] = before - len(r)

    # 4. Types
    r = r.rename(columns={"product_page_id": "product_id"})
    r["rating"] = pd.to_numeric(r["rating"], errors="coerce").astype("Int64")
    r["review_date"] = pd.to_datetime(r["created_date"].str[:10], format="%Y-%m-%d", errors="coerce")
    r["helpful_votes"] = r["_helpful"].astype(int)
    r["not_helpful_votes"] = pd.to_numeric(r["not_helpful_votes"], errors="coerce").fillna(0).astype(int)
    r["is_verified_buyer"] = r["is_verified_buyer"] == "t"

    # 5. Repair the text, then redact personal data inside it
    for col in ["headline", "comments"]:
        r[col] = r[col].map(clean_text).map(redact_text)
    blank = r["comments"].str.lower().isin(EMPTY_COMMENTS) | ~r["comments"].str.contains(r"\w", regex=True)
    emoji_only = blank & r["comments"].str.contains(r"[^\x00-\x7f]", regex=True)
    r["has_text"] = ~(blank & ~emoji_only)
    r["comments"] = r["comments"].where(r["has_text"], None)
    counts["comments_without_content"] = int((~r["has_text"]).sum())

    r["review_key"] = r["product_id"] + "_" + r["review_id"]
    r["is_negative"] = (r["rating"] <= 2).fillna(False).astype(bool)

    # 6. Only the columns listed here continue. Nickname, location and media links stop now.
    r = r[["review_key", "review_id", "product_id", "review_date", "rating", "is_negative",
           "headline", "comments", "has_text", "is_verified_buyer", "helpful_votes",
           "not_helpful_votes"]]

    # 7. Quarantine rows that cannot be used, with the reason
    reason = pd.Series("", index=r.index)
    reason[~r["product_id"].isin(products["product_id"])] += "unknown product;"
    reason[~r["rating"].between(1, 5).fillna(False)] += "invalid rating;"
    reason[r["review_date"].isna()] += "invalid date;"
    bad = reason != ""
    quarantine = r.loc[bad, ["review_key", "review_id", "product_id"]]        # IDs only, no review text
    quarantine = quarantine.assign(reason=reason[bad]).reset_index(drop=True)
    r = r[~bad].reset_index(drop=True)
    counts["quarantined"] = len(quarantine)
    counts["silver_rows"] = len(r)
    counts["silver_unique_reviews"] = int(r["review_id"].nunique())
    counts["silver_negative_rows"] = int(r["is_negative"].sum())

    assert_max_rate(len(quarantine), len(quarantine) + len(r), 0.05, "reviews in quarantine")
    validate_reviews(r, products)
    assert_columns_absent(quarantine, PII_COLS, "quarantine_reviews")
    return r, quarantine, counts


def validate_reviews(r, products):
    assert_min_rows(r, 20000, "reviews")
    assert_unique(r, "review_key", "reviews")
    assert_between(r, "rating", 1, 5, "reviews")
    assert_not_null(r, "review_date", "reviews")
    assert_foreign_key(r, "product_id", products, "product_id", "reviews")
    assert_max_rate((~r["has_text"]).sum(), len(r), 0.02, "reviews without usable text")
    assert_columns_absent(r, PII_COLS, "reviews")
    for col in ["headline", "comments"]:
        assert_no_match(r, col, EMAIL_RE, "reviews", "an email address")
        assert_no_match(r, col, PHONE_RE, "reviews", "a phone number")
        assert_no_match(r, col, HANDLE_RE, "reviews", "a social media handle")


# ---------- barcodes ----------
def clean_barcodes(raw, products):
    """Reviews carry the barcode of the shade bought. Open Beauty Facts is keyed by barcode."""
    b = raw.loc[raw["gtin"].str.fullmatch(r"\d{14}"), ["product_page_id", "gtin"]].drop_duplicates()
    b = b.rename(columns={"product_page_id": "product_id"})
    b = b[b["product_id"].isin(products["product_id"])]
    b["barcode"] = b["gtin"].str[1:].where(b["gtin"].str.startswith("0"), b["gtin"])   # GTIN-14 -> EAN-13
    b = b[["product_id", "barcode"]].drop_duplicates().sort_values(["product_id", "barcode"])
    assert_foreign_key(b, "product_id", products, "product_id", "product_barcodes")
    return b.reset_index(drop=True)


def run():
    raw_products, raw_reviews = read_bronze("makeup_products.csv"), read_bronze("makeup_reviews.csv")
    products = clean_products(raw_products)
    reviews, quarantine, counts = clean_reviews(raw_reviews, products)
    barcodes = clean_barcodes(raw_reviews, products)

    # Everything passed, so it is now safe to write
    os.makedirs(SILVER, exist_ok=True)
    for name, df in [("products", products), ("reviews", reviews), ("product_barcodes", barcodes),
                     ("quarantine_reviews", quarantine)]:
        df.to_parquet(f"{SILVER}/{name}.parquet", index=False,
                      coerce_timestamps="us", allow_truncated_timestamps=True)
        print(f"silver/{name}.parquet: {len(df)} rows")
    report = {"products": {"bronze_rows": len(raw_products), "silver_rows": len(products),
                           "brands_repaired": int((products["brand_was_repaired"]
                                                   & (products["brand"] != "Unknown")).sum()),
                           "brands_unknown": int((products["brand"] == "Unknown").sum())},
              "reviews": counts, "product_barcodes": {"silver_rows": len(barcodes)}}
    with open(f"{SILVER}/quality_report.json", "w") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
