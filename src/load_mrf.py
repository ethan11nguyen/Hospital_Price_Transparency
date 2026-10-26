"""Load a hospital price-transparency MRF (CMS v3.0 CSV tall template).

Part 1: read the file faithfully (all text, blanks kept as "").
Part 2: normalize headers, convert numeric columns, add a count confidence band.
"""
from pathlib import Path
from datetime import datetime
from pathlib import Path
import sys

import pandas as pd

DEFAULT_FILE = Path("data/raw/zsfg_mrf_downloaded_2026-09-21.csv")

# Column names AFTER normalization (these match the CMS template spelling)
NUMERIC_COLUMNS = [
    "standard_charge|gross",
    "standard_charge|discounted_cash",
    "standard_charge|negotiated_dollar",
    "standard_charge|negotiated_percentage",
    "standard_charge|min",
    "standard_charge|max",
    "median_amount",
    "10th_percentile",
    "90th_percentile",
]


# ---------- Part 1: faithful read ----------

def read_metadata(path):
    """Rows 1-2: file-level info (hospital name, last_updated_on, ...)."""
    meta = pd.read_csv(path, nrows=1, dtype=str, keep_default_na=False)
    return meta.iloc[0].to_dict()

def parse_mrf_date(text):
    """CMS requires YYYY-MM-DD but also accepts M/D/YYYY and MM/DD/YYYY."""
    text = text.strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"last_updated_on is not a date CMS accepts: {text!r}")

def read_charges(path):
    """Row 3 = column names, rows 4+ = one charge per row."""
    return pd.read_csv(path, skiprows=2, dtype=str, keep_default_na=False)


# ---------- Part 2: cleaning ----------

def normalize_header(name):
    """'standard_charge| gross' -> 'standard_charge|gross', 'Count' -> 'count'."""
    parts = [part.strip() for part in name.split("|")]
    return "|".join(parts).lower()


def to_number(series, column):
    """Convert text to numbers. Blanks become missing; anything else that
    isn't a clean number stops the program instead of being silently dropped."""
    is_blank = series.str.strip() == ""
    numbers = pd.to_numeric(series.where(~is_blank), errors="coerce")
    failed = ~is_blank & numbers.isna()
    if failed.any():
        examples = list(series[failed].unique()[:5])
        raise ValueError(f"{column}: {failed.sum()} values are not clean numbers, e.g. {examples}")
    return numbers


def count_band(raw):
    """CMS allows '0', '1 through 10', or whole numbers >= 11 (blank also allowed)."""
    raw = raw.strip()
    if raw in ("", "0"):
        return "none"
    if raw == "1 through 10":
        return "few"
    if raw.isdigit() and int(raw) >= 11:
        return "many"
    return "invalid"

def normalize_values(charges):
    """Valid values are case-insensitive per CMS; store them the way the
    data dictionary spells them. Codes themselves are left untouched."""
    type_columns = [c for c in charges.columns
                    if c.startswith("code|") and c.endswith("|type")]
    for column in type_columns:
        charges[column] = charges[column].str.strip().str.upper()

    for column in ["setting", "standard_charge|methodology", "billing_class"]:
        if column in charges.columns:
            charges[column] = charges[column].str.strip().str.lower()
    return charges


def clean_charges(raw):
    charges = raw.rename(columns=normalize_header)
    charges = normalize_values(charges)
    for column in NUMERIC_COLUMNS:
        charges[column] = to_number(charges[column], column)
    charges["count_band"] = charges["count"].map(count_band)
    return charges


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_FILE
    print("File:", path)

    meta = read_metadata(path)
    charges = clean_charges(read_charges(path))

    print("Hospital:", meta["hospital_name"])
    print("Last updated:", parse_mrf_date(meta["last_updated_on"]),
       f"(raw: {meta['last_updated_on']!r})", "| version:", meta["version"])
    print("Shape:", charges.shape)
    print("\nNon-missing values per numeric column:")
    print(charges[NUMERIC_COLUMNS].notna().sum())
    print("\nCount confidence bands:")
    print(charges["count_band"].value_counts())

    print("\nValues after normalization:")
    type_columns = [c for c in charges.columns if c.startswith("code|") and c.endswith("|type")]
    print("code types:", sorted(set(charges[type_columns].stack()) - {""}))
    for column in ["setting", "standard_charge|methodology"]:
        print(f"{column}:", sorted(charges[column].unique()))
