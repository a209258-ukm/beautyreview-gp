
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests


# Open Beauty Facts API
API_URL = "https://world.openbeautyfacts.org/cgi/search.pl"

# Limit the extraction for this initial project run.
SEARCH_TERM = "makeup"
PAGE_SIZE = 100
MAX_PAGES = 3

# Save raw data in the existing Bronze layer.
OUTPUT_DIR = Path("data/lake/bronze/open_beauty_facts")

HEADERS = {
    "User-Agent": "BeautyReviewProject/1.0 (UKM student project)"
}


def extract_obf_data():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for page in range(1, MAX_PAGES + 1):

        params = {
            "search_terms": SEARCH_TERM,
            "search_simple": 1,
            "action": "process",
            "json": 1,
            "page_size": PAGE_SIZE,
            "page": page,
            "fields": (
                "code,product_name,brands,categories,"
                "ingredients_text,quantity,packaging,"
                "countries,labels"
            )
        }

        print(f"Downloading page {page}...")

        try:
            response = requests.get(
                API_URL,
                params=params,
                headers=HEADERS,
                timeout=30
            )

            response.raise_for_status()

            # Check that the response contains valid JSON.
            data = response.json()

            products = data.get("products", [])

            if not products:
                print("No more products found.")
                break

            # Keep the original API response in JSON format.
            timestamp = datetime.now(timezone.utc).strftime(
                "%Y%m%d_%H%M%S"
            )

            output_file = OUTPUT_DIR / (
                f"obf_page_{page}_{timestamp}.json"
            )

            output_file.write_bytes(response.content)

            print(f"Saved: {output_file}")
            print(f"Products returned: {len(products)}")

            # Avoid sending requests too quickly.
            time.sleep(2)

        except requests.exceptions.RequestException as error:
            print(f"API request failed: {error}")
            break

        except ValueError:
            print("The API response was not valid JSON.")
            break

    print("Open Beauty Facts extraction completed.")


if __name__ == "__main__":
    extract_obf_data()
