"""Bronze -> silver for the Open Beauty Facts API responses.

Run from the project root, after scripts/extract_obf_api.py and src/transform_silver.py:
    python src/transform_obf.py

Reads   data/lake/bronze/open_beauty_facts/*.json
Writes  data/lake/silver/obf_products.parquet        one row per barcode
        data/lake/silver/quarantine_obf.parquet      barcodes of rejected records and the reason
        data/lake/silver/quality_report_obf.json     row counts at every step

Kept separate from transform_silver.py so an API outage cannot block the review data.
"""
import json
import os

import pandas as pd

from bronze import read_bronze_json
from quality import (assert_columns_absent, assert_max_rate, assert_min_rows, assert_no_match,
                     assert_not_null, assert_unique, expect)
from transform_silver import EMAIL_RE, SILVER, clean_text

FOLDER = "open_beauty_facts"
TEXT_COLS = ["product_name", "brands", "categories", "ingredients_text", "labels", "quantity"]
PLACEHOLDERS = {"", "unknown", "n/a", "na", "none", "null", "undefined", "-", "?"}

# Who added or edited a record is personal data, and we do not need it
CONTRIBUTOR_COLS = ["creator", "last_modified_by", "last_editor", "editors_tags", "informers_tags",
                    "photographers_tags", "correctors_tags", "checkers_tags"]


def standard_barcode(code):
    """One format everywhere: 13 digits, padded with zeros (UPC-12 -> EAN-13).

    This matches silver.product_barcodes. Returns None if it is not a real barcode length.
    """
    code = str(code or "").strip()
    if not (code.isascii() and code.isdigit()):
        return None
    digits = code.lstrip("0")
    if not 7 <= len(digits) <= 14:
        return None
    return digits.zfill(13)


def tidy(value):
    """Text -> clean text. Lists become 'a, b'. Placeholders become missing."""
    if isinstance(value, list):
        value = ", ".join(str(v) for v in value)
    text = clean_text(str(value)) if value is not None else ""
    return None if text.lower() in PLACEHOLDERS else text


def flatten(files):
    expect(files, f"bronze/{FOLDER}: no JSON files found. Run scripts/extract_obf_api.py first")
    rows = []
    for name, content in files:
        expect(isinstance(content, dict) and isinstance(content.get("products"), list),
               f"{name}: no 'products' list, so this is not a valid API response")
        rows += [{"source_file": name, "code": p.get("code"), **{c: p.get(c) for c in TEXT_COLS}}
                 for p in content["products"]]
    return pd.DataFrame(rows, columns=["source_file", "code", *TEXT_COLS], dtype=object)


def clean_obf(files, ulta_barcodes, min_rows=50):
    d = flatten(files)
    counts = {"bronze_files": len(files), "bronze_records": len(d)}
    assert_min_rows(d, min_rows, "bronze.open_beauty_facts")

    d["barcode"] = d["code"].map(standard_barcode)
    for col in TEXT_COLS:
        d[col] = d[col].map(tidy)
    d = d.rename(columns={"brands": "brand"})
    d["brand"] = d["brand"].map(lambda b: b.split(",")[0].strip() or None if isinstance(b, str) else None)

    # Quarantine first, so a broken record never replaces a good one below
    reason = pd.Series("", index=d.index)
    reason[d["barcode"].isna()] += "invalid barcode;"
    reason[d[["product_name", "brand", "ingredients_text"]].isna().all(axis=1)] += "no usable information;"
    bad = reason != ""
    quarantine = d.loc[bad, ["source_file", "code"]].astype("string").assign(reason=reason[bad])
    d = d[~bad]
    counts["quarantined"] = len(quarantine)
    assert_max_rate(len(quarantine), counts["bronze_records"], 0.30, "Open Beauty Facts records in quarantine")

    # Every run saves new files, so the same product appears many times. Keep the newest copy.
    # The file name ends in the download time: obf_page_<page>_<YYYYMMDD>_<HHMMSS>.json
    before = len(d)
    d = d.assign(_time=d["source_file"].str.extract(r"(\d{8}_\d{6})")[0].fillna(""))
    d = d.sort_values(["_time", "source_file"], kind="stable").drop_duplicates("barcode", keep="last")
    counts["removed_older_or_repeated"] = before - len(d)

    d["has_ingredients"] = d["ingredients_text"].notna()
    d["in_ulta_catalogue"] = d["barcode"].isin(set(ulta_barcodes))
    d = d[["barcode", "product_name", "brand", "categories", "ingredients_text", "labels", "quantity",
           "has_ingredients", "in_ulta_catalogue", "source_file"]]
    d = d.sort_values("barcode").reset_index(drop=True)
    counts["silver_rows"] = len(d)
    counts["with_ingredients"] = int(d["has_ingredients"].sum())
    counts["matched_to_ulta_by_barcode"] = int(d["in_ulta_catalogue"].sum())

    validate_obf(d)
    return d, quarantine.reset_index(drop=True), counts


def validate_obf(d):
    assert_min_rows(d, 1, "obf_products")
    assert_not_null(d, "barcode", "obf_products")
    assert_unique(d, "barcode", "obf_products")
    valid = d["barcode"].str.fullmatch(r"\d{13,14}")
    expect(valid.all(), f"obf_products.barcode: {(~valid).sum()} values are not 13 or 14 digits")
    assert_columns_absent(d, CONTRIBUTOR_COLS, "obf_products")
    for col in ["product_name", "ingredients_text"]:
        assert_no_match(d, col, EMAIL_RE, "obf_products", "an email address")


def run():
    ulta = pd.read_parquet(f"{SILVER}/product_barcodes.parquet")["barcode"]
    products, quarantine, counts = clean_obf(read_bronze_json(FOLDER), ulta)

    products.to_parquet(f"{SILVER}/obf_products.parquet", index=False)
    quarantine.to_parquet(f"{SILVER}/quarantine_obf.parquet", index=False)
    with open(f"{SILVER}/quality_report_obf.json", "w") as f:
        json.dump(counts, f, indent=2)
    print(json.dumps(counts, indent=2))
    if counts["matched_to_ulta_by_barcode"] == 0:
        print("WARNING: no Open Beauty Facts product shares a barcode with an Ulta product, "
              "so this data cannot be joined to the reviews yet.")


if __name__ == "__main__":
    os.makedirs(SILVER, exist_ok=True)
    run()
