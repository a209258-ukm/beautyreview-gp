"""Bronze -> silver for the lecturer's people pack: clean, validate, remove personal data.

Run from the project root, after unzipping the pack into data/raw/people_pack/:
    python src/transform_people.py

Writes to data/lake/silver/:
    people.parquet                    one row per person, with no direct identifiers
    interactions.parquet              one row per interaction
    quarantine_interactions.parquet   IDs of rejected rows and the reason
    quality_report_people.json        row counts at every step
and docs/people_pack_issues.csv, the list of problems found (counts only, no personal data).

Meaning of the pack in this project:
    people           customers of the beauty retailer in Malaysia
    transaction      a purchase            complaint        a product or order complaint
    enquiry          a product question    feedback         general feedback
    service_request  a return or exchange request
"""
import hashlib
import json
import os
import re

import pandas as pd
from dotenv import load_dotenv

from bronze import read_people_pack
from quality import (assert_between, assert_columns_absent, assert_columns_present,
                     assert_foreign_key, assert_max_rate, assert_min_rows, assert_no_match,
                     assert_not_null, assert_unique, expect)
from transform_silver import EMAIL_RE, PHONE_RE, SILVER, clean_text, redact_text

load_dotenv()

PEOPLE_COLS = ["person_id", "full_name", "email", "phone", "mykad", "state", "district", "signup_date"]
INTERACTION_COLS = ["interaction_id", "person_id", "date", "state", "district", "interaction_type",
                    "channel", "amount_myr", "notes"]
IDENTIFIERS = ["person_id", "full_name", "email", "phone", "mykad"]      # never reach Silver

STATES = ["Johor", "Kedah", "Kelantan", "Melaka", "Negeri Sembilan", "Pahang", "Perak", "Perlis",
          "Pulau Pinang", "Sabah", "Sarawak", "Selangor", "Terengganu", "WP Kuala Lumpur",
          "WP Labuan", "WP Putrajaya"]
STATE_MAP = {s.lower(): s for s in STATES} | {
    "johore": "Johor", "jhr": "Johor", "ktn": "Kelantan", "ns": "Negeri Sembilan",
    "n. sembilan": "Negeri Sembilan", "prk": "Perak", "penang": "Pulau Pinang",
    "p. pinang": "Pulau Pinang", "sel.": "Selangor", "sgr": "Selangor", "kl": "WP Kuala Lumpur",
    "kuala lumpur": "WP Kuala Lumpur", "w.p. kuala lumpur": "WP Kuala Lumpur"}

ACTIONS = {"transaction": "purchase", "complaint": "complaint", "enquiry": "product question",
           "feedback": "general feedback", "service_request": "return or exchange request"}
CHANNELS = {"mobile_app", "counter", "phone", "online"}

AGE_YEAR = 2026                          # fixed, so running the script again gives the same result
MYKAD_RE = re.compile(r"\d{6}-\d{2}-\d{4}")
MYKAD_IN_TEXT_RE = re.compile(r"(?<!\d)\d{6}-?\d{2}-?\d{4}(?!\d)")
EXAMPLE_SALT = "change-this-to-a-long-random-phrase"


# ---------- helpers ----------
def get_salt():
    salt = os.getenv("PII_SALT", "")
    if salt in ("", EXAMPLE_SALT):
        raise RuntimeError("Set your own secret PII_SALT in .env first. The example value is in GitHub, "
                           "so anyone could use it to reverse the hashes. In the terminal, run:\n"
                           '  sed -i "s/^PII_SALT=.*/PII_SALT=$(openssl rand -hex 24)/" .env')
    return salt


def hash_value(value, salt):
    return hashlib.sha256((salt + str(value).strip().lower()).encode()).hexdigest()[:16]


def standard_state(value):
    return STATE_MAP.get(value.strip().lower())


def age_group(mykad):
    """The first two digits of a MyKad are the birth year. Only the age band is kept."""
    if not MYKAD_RE.fullmatch(mykad.strip()):
        return "Unknown"
    yy = int(mykad.strip()[:2])
    age = AGE_YEAR - (2000 + yy if yy <= AGE_YEAR % 100 else 1900 + yy)
    for limit, label in [(24, "<25"), (34, "25-34"), (44, "35-44"), (54, "45-54")]:
        if age <= limit:
            return label
    return "55+"


def parse_amount(text):
    """'RM 45.90', 'RM45.90', '45.90 MYR' and '45.90' -> 45.90. Anything else -> missing."""
    found = re.fullmatch(r"(?:RM\s*)?(\d[\d,]*(?:\.\d+)?)(?:\s*MYR)?", text.strip(), flags=re.I)
    return float(found.group(1).replace(",", "")) if found else None


# ---------- people ----------
def clean_people(raw, salt):
    assert_columns_present(raw, PEOPLE_COLS, "people pack: people")
    counts = {"bronze_rows": len(raw)}
    p = raw[PEOPLE_COLS].drop_duplicates()
    counts["removed_exact_duplicates"] = len(raw) - len(p)
    assert_unique(p, "person_id", "people (after removing exact duplicates)")

    # The same person registered twice: name, email, phone and MyKad are all identical.
    # The lowest ID is kept, and the other ID is translated so no interaction is lost.
    same = [p[c].str.strip().str.lower() for c in ["full_name", "email", "phone", "mykad"]]
    p = p.assign(main_id=p.groupby(same)["person_id"].transform("min"))
    id_map = p.set_index("person_id")["main_id"]
    counts["merged_second_accounts"] = int((id_map.index != id_map).sum())
    p = p[p["person_id"] == p["main_id"]].copy()

    p["person_key"] = p["person_id"].map(lambda v: hash_value(v, salt))
    p["state"] = p["state"].map(standard_state)
    p["district"] = p["district"].str.strip()
    p["age_group"] = p["mykad"].map(age_group)
    signup = pd.to_datetime(p["signup_date"], format="%Y-%m-%d", errors="coerce")
    p["signup_month"] = signup.dt.to_period("M").dt.to_timestamp()
    counts["age_unknown_invalid_mykad"] = int((p["age_group"] == "Unknown").sum())

    signup_by_id = pd.Series(signup.values, index=p["person_id"].values)
    p = p[["person_key", "state", "district", "age_group", "signup_month"]]
    p = p.sort_values("person_key").reset_index(drop=True)
    counts["silver_rows"] = len(p)
    validate_people(p)
    return p, id_map, signup_by_id, counts


def validate_people(p):
    assert_min_rows(p, 100, "people")
    assert_unique(p, "person_key", "people")
    for col in ["state", "district", "signup_month"]:
        assert_not_null(p, col, "people")
    expect(p.groupby("district")["state"].nunique().max() == 1, "people: a district appears in two states")
    assert_max_rate((p["age_group"] == "Unknown").sum(), len(p), 0.05, "people without a valid MyKad")
    assert_columns_absent(p, IDENTIFIERS, "people")


# ---------- interactions ----------
def clean_interactions(raw, people, id_map, signup_by_id, salt):
    assert_columns_present(raw, INTERACTION_COLS, "people pack: interactions")
    counts = {"bronze_rows": len(raw)}
    i = raw[INTERACTION_COLS].drop_duplicates()
    counts["removed_exact_duplicates"] = len(raw) - len(i)

    main_id = i["person_id"].map(id_map)
    counts["moved_to_main_account"] = int((main_id.notna() & (main_id != i["person_id"])).sum())
    i["person_key"] = main_id.map(lambda v: hash_value(v, salt), na_action="ignore")
    i["interaction_date"] = pd.to_datetime(i["date"], format="%Y-%m-%d", errors="coerce")
    i["interaction_month"] = i["interaction_date"].dt.to_period("M").dt.to_timestamp()

    raw_state = i["state"]
    i["state"] = raw_state.map(standard_state)
    counts["state_names_fixed"] = int((i["state"].notna() & (i["state"] != raw_state)).sum())
    i["district"] = i["district"].str.strip()

    raw_amount = i["amount_myr"].str.strip()
    i["amount_myr"] = raw_amount.map(parse_amount).astype(float)
    counts["amounts_with_currency_text_fixed"] = int(
        (i["amount_myr"].notna() & raw_amount.str.contains("[A-Za-z]")).sum())
    i["customer_action"] = i["interaction_type"].map(ACTIONS)
    i["notes"] = i["notes"].map(clean_text).map(
        lambda t: MYKAD_IN_TEXT_RE.sub("[MYKAD]", redact_text(t)))

    # Quarantine rows that cannot be trusted
    is_purchase = i["interaction_type"] == "transaction"
    district_state = people.drop_duplicates("district").set_index("district")["state"]
    expected_state = i["district"].map(district_state)
    reason = pd.Series("", index=i.index)
    reason[i["person_key"].isna()] += "unknown person;"
    reason[i["interaction_date"].isna()] += "invalid date;"
    reason[i["interaction_date"] > pd.Timestamp.now()] += "date in the future;"
    reason[i["interaction_date"] < main_id.map(signup_by_id)] += "before sign-up;"
    reason[i["state"].isna()] += "unknown state;"
    reason[i["state"].notna() & expected_state.notna() & (i["state"] != expected_state)] += "district not in state;"
    reason[i["customer_action"].isna()] += "unknown interaction type;"
    reason[~i["channel"].isin(CHANNELS)] += "unknown channel;"
    reason[is_purchase & ~(i["amount_myr"] > 0)] += "purchase without a valid amount;"
    reason[~is_purchase & (raw_amount != "")] += "amount on a non-purchase;"
    bad = reason != ""
    quarantine = i.loc[bad, ["interaction_id"]].assign(reason=reason[bad]).reset_index(drop=True)
    counts["quarantined"] = len(quarantine)
    assert_max_rate(len(quarantine), len(i), 0.05, "interactions in quarantine")

    i = i.loc[~bad, ["interaction_id", "person_key", "interaction_date", "interaction_month", "state",
                     "district", "interaction_type", "customer_action", "channel", "amount_myr", "notes"]]
    i = i.sort_values("interaction_id").reset_index(drop=True)
    counts["silver_rows"] = len(i)
    validate_interactions(i, people)
    return i, quarantine, counts


def validate_interactions(i, people):
    assert_min_rows(i, 500, "interactions")
    assert_unique(i, "interaction_id", "interactions")
    assert_foreign_key(i, "person_key", people, "person_key", "interactions")
    for col in ["interaction_date", "state", "customer_action"]:
        assert_not_null(i, col, "interactions")
    assert_between(i[i["interaction_type"] == "transaction"], "amount_myr", 0.01, 10000, "interactions")
    assert_columns_absent(i, IDENTIFIERS, "interactions")
    for pattern, label in [(EMAIL_RE, "an email address"), (PHONE_RE, "a phone number"),
                           (MYKAD_IN_TEXT_RE, "a MyKad number")]:
        assert_no_match(i, "notes", pattern, "interactions", label)


# ---------- list of problems for the report ----------
def list_issues(people, p_counts, i_counts):
    bad_mykad = (~people.drop_duplicates()["mykad"].str.strip().str.fullmatch(MYKAD_RE.pattern)).sum()
    rows = [
        ("people.csv", "all", "Uniqueness", "The same row appears twice",
         p_counts["removed_exact_duplicates"], "FIX: one copy kept"),
        ("people.csv", "person_id", "Uniqueness", "One person has two IDs (same name, email, phone and MyKad)",
         p_counts["merged_second_accounts"], "FIX: merged into the first ID"),
        ("people.csv", "mykad", "Validity", "MyKad has the wrong number of digits",
         int(bad_mykad), "KEEP: person kept, age group set to Unknown"),
        ("interactions.csv", "person_id", "Uniqueness", "Interaction uses a person's second ID",
         i_counts["moved_to_main_account"], "FIX: moved to the first ID"),
        ("interactions.csv", "state", "Consistency", "State written in a different way, such as SGR or KL",
         i_counts["state_names_fixed"], "FIX: standard state name"),
        ("interactions.csv", "amount_myr", "Consistency", "Amount contains RM or MYR",
         i_counts["amounts_with_currency_text_fixed"], "FIX: converted to a number"),
        ("interactions.csv", "several", "Validity / Referential integrity",
         "Row cannot be trusted (see quarantine reasons)", i_counts["quarantined"], "QUARANTINE"),
    ]
    issues = pd.DataFrame(rows, columns=["file", "column", "dimension", "problem", "rows_affected", "action"])
    return issues[issues["rows_affected"] > 0]


def run():
    salt = get_salt()
    raw_people, raw_interactions = read_people_pack("people.csv"), read_people_pack("interactions.csv")
    people, id_map, signup_by_id, p_counts = clean_people(raw_people, salt)
    interactions, quarantine, i_counts = clean_interactions(raw_interactions, people, id_map, signup_by_id, salt)

    # Everything passed, so it is now safe to write
    os.makedirs(SILVER, exist_ok=True)
    os.makedirs("docs", exist_ok=True)
    for name, df in [("people", people), ("interactions", interactions),
                     ("quarantine_interactions", quarantine)]:
        df.to_parquet(f"{SILVER}/{name}.parquet", index=False,
                      coerce_timestamps="us", allow_truncated_timestamps=True)
        print(f"silver/{name}.parquet: {len(df)} rows")
    report = {"people": p_counts, "interactions": i_counts}
    with open(f"{SILVER}/quality_report_people.json", "w") as f:
        json.dump(report, f, indent=2)
    list_issues(raw_people, p_counts, i_counts).to_csv("docs/people_pack_issues.csv", index=False)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    run()
