"""Read the raw Kaggle files. Bronze is only ever read here, never written.

BRONZE_SOURCE=local  reads data/lake/bronze/ (default)
BRONZE_SOURCE=s3     reads the same files from object storage, using the keys
                     written by scripts/upload_to_bronze.py
"""
import io
import os

import pandas as pd
from dotenv import load_dotenv

load_dotenv()
BRONZE = "data/lake/bronze"


def read_bronze(filename):
    """Every column is read as text so nothing changes silently.

    keep_default_na=False matters: pandas would otherwise turn the literal
    text "NA" and "None" into missing values without telling us.
    """
    path = f"{BRONZE}/{filename}"
    if os.getenv("BRONZE_SOURCE", "local") == "s3":
        from lake import BUCKET, get_s3
        source = io.BytesIO(get_s3().get_object(Bucket=BUCKET, Key=path)["Body"].read())
    else:
        source = path
    return pd.read_csv(source, dtype=str, keep_default_na=False)
