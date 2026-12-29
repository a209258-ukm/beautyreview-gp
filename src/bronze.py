"""Read the raw Kaggle files. Bronze is only ever read here, never written.

BRONZE_SOURCE=local  reads data/lake/bronze/ (default)
BRONZE_SOURCE=s3     reads the same files from object storage, using the keys
                     written by scripts/upload_to_bronze.py
"""
import glob
import io
import json
import os

import pandas as pd
from dotenv import load_dotenv

load_dotenv()
BRONZE = "data/lake/bronze"


def read_people_pack(filename):
    """The people pack has its own folder, which .gitignore keeps out of GitHub."""
    return _read_csv(f"data/raw/people_pack/{filename}", f"bronze/people_pack/{filename}")


def read_bronze(filename):
    return _read_csv(f"{BRONZE}/{filename}", f"{BRONZE}/{filename}")


def _read_csv(path, key):
    """Every column is read as text so nothing changes silently.

    keep_default_na=False matters: pandas would otherwise turn the literal
    text "NA" and "None" into missing values without telling us.
    """
    if os.getenv("BRONZE_SOURCE", "local") == "s3":
        from lake import BUCKET, get_s3
        source = io.BytesIO(get_s3().get_object(Bucket=BUCKET, Key=key)["Body"].read())
    else:
        source = path
    return pd.read_csv(source, dtype=str, keep_default_na=False)


def read_bronze_json(folder):
    """Return [(file name, content)] for every JSON file in a Bronze folder, oldest name first."""
    prefix = f"{BRONZE}/{folder}/"
    if os.getenv("BRONZE_SOURCE", "local") == "s3":
        from lake import BUCKET, get_s3
        s3 = get_s3()
        pages = s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=prefix)
        keys = [o["Key"] for page in pages for o in page.get("Contents", []) if o["Key"].endswith(".json")]
        return [(os.path.basename(k), json.loads(s3.get_object(Bucket=BUCKET, Key=k)["Body"].read()))
                for k in sorted(keys)]
    files = []
    for path in sorted(glob.glob(f"{prefix}*.json")):
        with open(path, encoding="utf-8") as f:
            files.append((os.path.basename(path), json.load(f)))
    return files
