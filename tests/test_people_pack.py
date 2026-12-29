"""Test the people pack cleaning with made-up people. The real pack is not used and nothing is written.

Run from the project root:  python tests/test_people_pack.py
"""
import sys

sys.path.insert(0, "src")

import pandas as pd                                 # noqa: E402

import transform_people as tp                       # noqa: E402
from quality import DataQualityError                # noqa: E402

SALT = "test-salt"
people = pd.DataFrame([{
    "person_id": f"T{n:05d}", "full_name": f"Test Person {n}", "email": f"test{n}@example.com",
    "phone": f"012-{n:07d}", "mykad": f"900101-10-{n:04d}", "state": "Selangor", "district": "Petaling",
    "signup_date": "2024-05-20"} for n in range(200)])
people.loc[1, "mykad"] = "12345"                                                   # invalid MyKad
second = people.loc[[0]].assign(person_id="T90000")                                # same person, second ID
raw_people = pd.concat([people, people.loc[[5]], second], ignore_index=True)       # plus an exact duplicate

raw = pd.DataFrame([{
    "interaction_id": f"X{n:05d}", "person_id": f"T{n % 200:05d}", "date": "2025-03-15", "state": "Selangor",
    "district": "Petaling", "interaction_type": "transaction", "channel": "online",
    "amount_myr": "45.90", "notes": "Paid"} for n in range(600)])
raw.loc[0, ["person_id", "state", "amount_myr"]] = ["T90000", " SGR ", "RM 45.90"]
raw.loc[1, ["interaction_type", "amount_myr", "notes"]] = [
    "complaint", "", "Call 012-3456789 or a@b.com, IC 900101-10-1234"]
raw.loc[2, "person_id"] = "T99999"
raw.loc[3, "date"] = "2025-02-30"
raw.loc[4, "date"] = "2020-01-01"
raw.loc[5, "state"] = "Johor"
raw.loc[6, "amount_myr"] = "-5"
results = []


def check(name, ok):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}")


def stops(name, action):
    try:
        action()
        check(f"{name}: the pipeline did NOT stop", False)
    except DataQualityError as error:
        check(f"{name}\n      stopped with: {error}", True)


def interactions(data):
    return tp.clean_interactions(data, silver_people, id_map, signup, SALT)


silver_people, id_map, signup, p_counts = tp.clean_people(raw_people, SALT)
silver, quarantine, counts = interactions(raw)
row, reasons = silver.set_index("interaction_id"), quarantine.set_index("interaction_id")["reason"]

check("duplicates and second accounts are removed", len(silver_people) == 200)
check("interactions of a second account move to the first",
      row.loc["X00000", "person_key"] == tp.hash_value("T00000", SALT))
check("an invalid MyKad gives age group Unknown", (silver_people["age_group"] == "Unknown").sum() == 1)
check("state and amount formats are fixed",
      row.loc["X00000", "state"] == "Selangor" and row.loc["X00000", "amount_myr"] == 45.90)
check("personal data in notes is masked", row.loc["X00001", "notes"] == "Call [PHONE] or [EMAIL], IC [MYKAD]")
check("untrusted rows are quarantined with the right reason", dict(reasons) == {
    "X00002": "unknown person;", "X00003": "invalid date;", "X00004": "before sign-up;",
    "X00005": "district not in state;", "X00006": "purchase without a valid amount;"})
check("quarantine holds IDs and reasons only", list(quarantine.columns) == ["interaction_id", "reason"])
check("every row is accounted for", counts["bronze_rows"] == counts["silver_rows"] + counts["quarantined"])
values = set(silver_people.astype(str).to_numpy().ravel()) | set(silver.astype(str).to_numpy().ravel())
originals = set(raw_people[tp.IDENTIFIERS].to_numpy().ravel())
check("no original ID, name, email, phone or MyKad is left in Silver", not values & originals)
check("running it twice gives the same result", interactions(raw)[0].equals(silver))

stops("a column disappears", lambda: tp.clean_people(raw_people.drop(columns="mykad"), SALT))
stops("many interactions have an unknown person", lambda: interactions(raw.assign(person_id="T99999")))
stops("two interactions share an ID", lambda: tp.validate_interactions(
    silver.assign(interaction_id="X1"), silver_people))
stops("an email column reaches Silver", lambda: tp.validate_people(silver_people.assign(email="a@b.com")))
stops("a MyKad number is left in the notes", lambda: tp.validate_interactions(
    silver.assign(notes="900101-10-1234"), silver_people))

print(f"\n{sum(results)} of {len(results)} checks passed")
sys.exit(0 if all(results) else 1)
