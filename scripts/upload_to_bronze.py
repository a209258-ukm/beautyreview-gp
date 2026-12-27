
import os
import boto3
from dotenv import load_dotenv
from botocore.exceptions import ClientError

# Load project credentials
load_dotenv()

# S3-compatible storage configuration
endpoint = os.getenv("S3_ENDPOINT")
access_key = os.getenv("S3_ACCESS_KEY")
secret_key = os.getenv("S3_SECRET_KEY")
bucket = os.getenv("S3_BUCKET")

# Connect to Silo (S3-compatible storage)
s3 = boto3.client(
    "s3",
    endpoint_url=endpoint,
    aws_access_key_id=access_key,
    aws_secret_access_key=secret_key,
    region_name="us-east-1"
)

# Check that the bucket exists
try:
    s3.head_bucket(Bucket=bucket)
    print(f"Connected successfully to bucket: {bucket}")
except ClientError as e:
    raise RuntimeError(
        f"Cannot access bucket '{bucket}'. Check your endpoint, "
        "credentials and bucket name."
    ) from e

# Original Kaggle CSV files
files = [
    "data/lake/bronze/makeup_products.csv",
    "data/lake/bronze/makeup_reviews.csv"
]

# Upload without modifying the original files
for file_path in files:
    if not os.path.isfile(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    object_key = file_path

    s3.upload_file(
        Filename=file_path,
        Bucket=bucket,
        Key=object_key
    )

    print(f"Uploaded: {file_path} -> {bucket}/{object_key}")

print("Bronze layer upload completed!")
