import sys
from pathlib import Path
import pandas as pd
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.db import get_engine

ROOT = Path(__file__).resolve().parents[1]
REVIEWS_FILE = ROOT / "data/lake/silver/reviews.parquet"
TOPICS_FILE = ROOT / "kedaibuku_dbt/seeds/complaint_topics.csv"

KEYWORDS = {
    "shade_match": [
        "shade", "colour", "color", "skin tone", "undertone",
        "too dark", "too light", "not dark enough", "doesn't match",
        "does not match", "oxidiz"
    ],
    "skin_reaction": [
        "irritat", "breakout", "break out", "acne", "itch",
        "itchy", "rash", "allergic", "allergy", "burning",
        "burned", "reaction", "sensitive skin"
    ],
    "longevity": [
        "doesn't last", "does not last", "didn't last",
        "fade", "fades", "smudge", "crease", "transfer",
        "wear off"
    ],
    "texture_application": [
        "cakey", "patchy", "hard to blend", "difficult to blend",
        "sticky", "oily", "dry", "thick", "texture",
        "powdery", "clumpy", "flaky"
    ],
    "packaging": [
        "packaging", "pump", "bottle", "leak", "leaking",
        "broken", "dispenser", "container", "cap"
    ],
    "price_value": [
        "expensive", "overpriced", "price", "not worth",
        "value", "cost", "too little"
    ],
    "scent": [
        "smell", "scent", "fragrance", "odor", "odour", "perfume"
    ],
    "delivery_service": [
        "delivery", "shipping", "shipped", "arrived late",
        "wrong item", "missing item", "damaged order",
        "late order"
    ]
}


def main():
    reviews = pd.read_parquet(REVIEWS_FILE)
    topics = pd.read_csv(TOPICS_FILE)

    negative = reviews[
        (reviews["is_negative"] == True) &
        (reviews["has_text"] == True)
    ].copy()

    records = []

    for row in negative.itertuples(index=False):
        headline = str(row.headline or "")
        comments = str(row.comments or "")
        review_text = (headline + " " + comments).lower()

        matched = []

        for topic, words in KEYWORDS.items():
            if any(word in review_text for word in words):
                matched.append(topic)

        if not matched:
            matched = ["other"]

        for topic in matched:
            records.append({
                "review_key": row.review_key,
                "topic_code": topic,
                "confidence": None
            })

    result = pd.DataFrame(records)

    valid_topics = set(topics["topic_code"])
    invalid = set(result["topic_code"]) - valid_topics

    if invalid:
        raise ValueError(f"Unknown topics: {invalid}")

    engine = get_engine()

    sql = text("""
        INSERT INTO silver.review_complaints
            (review_key, topic_code, confidence)
        VALUES
            (:review_key, :topic_code, :confidence)
        ON CONFLICT (review_key, topic_code)
        DO UPDATE SET confidence = EXCLUDED.confidence
    """)

    with engine.begin() as conn:
        conn.execute(sql, result.to_dict("records"))

        summary = conn.execute(text("""
            SELECT topic_code, COUNT(*) AS complaint_reviews
            FROM silver.review_complaints
            GROUP BY topic_code
            ORDER BY complaint_reviews DESC
        """)).fetchall()

    print("Negative reviews analysed:", len(negative))
    print("Complaint records generated:", len(result))
    print("\nComplaint topic results:")

    for topic, count in summary:
        print(f"{topic}: {count}")

    print("\nCOMPLAINT TAGGING COMPLETED")


if __name__ == "__main__":
    main()
