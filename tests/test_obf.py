"""Test the Open Beauty Facts cleaning with small made-up records. Nothing is written.

Run from the project root:  python tests/test_obf.py
"""
import sys

sys.path.insert(0, "src")

from quality import DataQualityError                              # noqa: E402
from transform_obf import clean_obf, standard_barcode, validate_obf      # noqa: E402

OLD, NEW = "obf_page_2_20261201_060000.json", "obf_page_1_20261202_060000.json"


def product(code, **fields):
    return {"code": code, **fields}


def response(*products):
    return {"count": len(products), "page": 1, "products": list(products)}


FILES = [
    (OLD, response(product("3605972572325", product_name="Old name", brands="Brand A,Brand B"),
                   product("0810070331276", product_name="Blush &amp; Glow", ingredients_text="unknown"),
                   product("773602345830", product_name="CrÃ¨me", ingredients_text="Aqua,  Glycerin"))),
    (NEW, response(product("3605972572325", product_name="New name", brands="Brand A,Brand B"),
                   product("ABC123", product_name="Bad barcode"),
                   product("4005900000001", product_name="", brands=""))),
]
results = []


def check(name, ok):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}")


def stops(name, action):
    try:
        action()
        check(f"{name}: the pipeline did NOT stop", False)
    except DataQualityError as error:
        check(f"{name}\n      stopped with: {error}", True)


def run(files, **options):
    return clean_obf(files, ["0773602345830"], **options)


# 2 of 6 records are bad (33%), so add good ones to stay under the 30% limit
good = [(NEW, response(*[product(f"40059000{n:05d}", product_name=f"Item {n}") for n in range(10, 20)]))]
silver, quarantine, counts = run(FILES + good, min_rows=1)
row = silver.set_index("barcode")

check("12-digit and 14-digit codes become the same 13-digit barcode",
      standard_barcode("773602345830") == standard_barcode("00773602345830") == "0773602345830")
check("the newest copy of a repeated product is kept", row.loc["3605972572325", "product_name"] == "New name")
check("only the main brand is kept", row.loc["3605972572325", "brand"] == "Brand A")
check("HTML codes and broken characters are repaired",
      row.loc["0810070331276", "product_name"] == "Blush & Glow" and row.loc["0773602345830", "product_name"] == "Crème")
check("'unknown' ingredients count as missing", not row.loc["0810070331276", "has_ingredients"])
check("a shared barcode is matched to Ulta", bool(row.loc["0773602345830", "in_ulta_catalogue"]))
check("bad records are quarantined with a reason",
      sorted(quarantine["reason"]) == ["invalid barcode;", "no usable information;"])
check("every record is accounted for",
      counts["bronze_records"] == counts["silver_rows"] + counts["quarantined"] + counts["removed_older_or_repeated"])

stops("no API files were downloaded", lambda: run([]))
stops("the API returned an error page as JSON", lambda: run([(NEW, {"error": "too many requests"})]))
stops("the API returned almost nothing", lambda: run(FILES[:1]))
stops("too many records are unusable", lambda: run(FILES, min_rows=1))
stops("two rows share a barcode", lambda: validate_obf(silver.assign(barcode="0773602345830")))
stops("a contributor name reaches Silver", lambda: validate_obf(silver.assign(creator="someone")))

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)
