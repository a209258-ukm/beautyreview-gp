"""Upload the API responses and the people pack to object storage, unchanged.

Run from the project root:  python scripts/upload_other_bronze.py
scripts/upload_to_bronze.py handles the two Kaggle files.
"""
import glob
import os
import sys

sys.path.insert(0, "src")

from lake import BUCKET, get_s3      # noqa: E402

FILES = [   # local files, folder in the bucket (must match src/bronze.py)
    ("data/lake/bronze/open_beauty_facts/*.json", "data/lake/bronze/open_beauty_facts"),
    ("data/raw/people_pack/people.csv", "bronze/people_pack"),
    ("data/raw/people_pack/interactions.csv", "bronze/people_pack"),
]


def run():
    s3 = get_s3()
    if BUCKET not in [b["Name"] for b in s3.list_buckets().get("Buckets", [])]:
        s3.create_bucket(Bucket=BUCKET)
    for pattern, folder in FILES:
        paths = sorted(glob.glob(pattern))
        if not paths:
            print(f"NOTE: nothing to upload for {pattern}")
        for path in paths:
            key = f"{folder}/{os.path.basename(path)}"
            s3.upload_file(path, BUCKET, key)
            print(f"Uploaded: {path} -> {BUCKET}/{key}")


if __name__ == "__main__":
    run()
