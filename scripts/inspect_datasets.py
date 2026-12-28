
import pandas as pd

products = pd.read_csv(
    "data/lake/bronze/makeup_products.csv"
)

reviews = pd.read_csv(
    "data/lake/bronze/makeup_reviews.csv"
)

print("===== PRODUCT DATASET =====")

print("Shape:", products.shape)
print("\nColumns:")
print(products.columns.tolist())

print("\nMissing Values:")
print(products.isnull().sum())

print("\nDuplicates:", products.duplicated().sum())

print("\n===== REVIEW DATASET =====")

print("Shape:", reviews.shape)
print("\nColumns:")
print(reviews.columns.tolist())

print("\nMissing Values:")
print(reviews.isnull().sum())

print("\nDuplicates:", reviews.duplicated().sum())

print("\nSample Reviews:")
print(reviews.head())
