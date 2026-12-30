
import sys
from pathlib import Path

import pandas as pd
from sentence_transformers import SentenceTransformer
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.db import get_engine


# Configuration
DATA_PATH = "data/lake/silver/reviews.parquet"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
BATCH_SIZE = 64


def main():
    print("Loading Silver reviews...")

    df = pd.read_parquet(DATA_PATH)

    # Select negative reviews that contain text
    df = df[
        (df["is_negative"] == True) &
        (df["has_text"] == True)
    ].copy()

    # Combine headline and comments
    df["review_text"] = (
        df["headline"].fillna("").astype(str) + " " +
        df["comments"].fillna("").astype(str)
    ).str.strip()

    df = df[df["review_text"] != ""]
    df = df.drop_duplicates(subset=["review_key"])

    print(f"Negative reviews with text: {len(df)}")

    if df.empty:
        print("No reviews available for embedding.")
        return

    print(f"Loading model: {MODEL_NAME}")
    model = SentenceTransformer(MODEL_NAME)

    engine = get_engine()

    insert_sql = text("""
        INSERT INTO silver.review_embeddings
            (review_key, embedding, model_name)
        VALUES
            (:review_key, CAST(:embedding AS vector), :model_name)
        ON CONFLICT (review_key)
        DO UPDATE SET
            embedding = EXCLUDED.embedding,
            model_name = EXCLUDED.model_name,
            created_at = CURRENT_TIMESTAMP
    """)

    total = len(df)

    with engine.begin() as conn:
        for start in range(0, total, BATCH_SIZE):
            batch = df.iloc[start:start + BATCH_SIZE]

            embeddings = model.encode(
                batch["review_text"].tolist(),
                show_progress_bar=False,
                convert_to_numpy=True,
                normalize_embeddings=True
            )

            records = []

            for (_, row), embedding in zip(
                batch.iterrows(), embeddings
            ):
                vector_string = "[" + ",".join(
                    str(float(value)) for value in embedding
                ) + "]"

                records.append({
                    "review_key": str(row["review_key"]),
                    "embedding": vector_string,
                    "model_name": MODEL_NAME
                })

            conn.execute(insert_sql, records)

            processed = min(start + len(batch), total)
            print(f"Processed {processed}/{total} reviews")

    with engine.connect() as conn:
        count = conn.execute(text("""
            SELECT COUNT(*)
            FROM silver.review_embeddings
        """)).scalar_one()

    print(f"Total embeddings in database: {count}")
    print("EMBEDDING GENERATION COMPLETED")


if __name__ == "__main__":
    main()
