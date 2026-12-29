"""Small data quality assertions. A failed check stops the pipeline."""


class DataQualityError(Exception):
    pass


def expect(condition, message):
    if not condition:
        raise DataQualityError(message)


def assert_min_rows(df, n, table):
    expect(len(df) >= n, f"{table}: expected at least {n} rows, got {len(df)}")


def assert_unique(df, col, table):
    dupes = df[col].duplicated().sum()
    expect(dupes == 0, f"{table}.{col}: {dupes} duplicate values")


def assert_not_null(df, col, table):
    nulls = df[col].isna().sum()
    expect(nulls == 0, f"{table}.{col}: {nulls} null values")


def assert_between(df, col, low, high, table):
    bad = (~df[col].between(low, high)).sum()
    expect(bad == 0, f"{table}.{col}: {bad} values outside [{low}, {high}]")


def assert_foreign_key(df, col, ref_df, ref_col, table):
    orphans = (~df[col].isin(ref_df[ref_col])).sum()
    expect(orphans == 0, f"{table}.{col}: {orphans} values not found in {ref_col}")


# ---------- added for the Ulta Silver layer ----------
def assert_columns_present(df, cols, table):
    missing = [c for c in cols if c not in df.columns]
    expect(not missing, f"{table}: missing columns {missing}")


def assert_columns_absent(df, cols, table):
    found = [c for c in cols if c in df.columns]
    expect(not found, f"{table}: personal data columns still present {found}")


def assert_max_rate(bad_rows, total_rows, max_rate, message):
    rate = bad_rows / total_rows if total_rows else 1
    expect(rate <= max_rate, f"{message}: {rate:.1%} is above the {max_rate:.0%} limit")


def assert_no_match(df, col, pattern, table, label):
    hits = df[col].str.contains(pattern, na=False).sum()
    expect(hits == 0, f"{table}.{col}: {hits} rows still contain {label}")
