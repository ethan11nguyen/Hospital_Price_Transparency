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

# Wide-format payer-specific field -> the tall column it becomes
PAYER_FIELDS = {
    "negotiated_dollar": "standard_charge|negotiated_dollar",
    "negotiated_percentage": "standard_charge|negotiated_percentage",
    "negotiated_algorithm": "standard_charge|negotiated_algorithm",
    "methodology": "standard_charge|methodology",
    "median_amount": "median_amount",
    "10th_percentile": "10th_percentile",
    "90th_percentile": "90th_percentile",
    "count": "count",
    "additional_payer_notes": "additional_payer_notes",
}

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

def clean_name(text):
    """'[KAISER FOUNDATION HEALTH PLAN, INC.]' -> 'KAISER FOUNDATION HEALTH PLAN, INC.'"""
    text = text.strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1].strip()
    return text


def parse_wide_header(name):
    """Return (field, payer, plan) for a payer-specific wide column, else None."""
    parts = [p.strip() for p in name.split("|")]
    first = parts[0].lower()
    # standard_charge | payer | plan | field
    if first == "standard_charge" and len(parts) == 4 and parts[3].lower() in PAYER_FIELDS:
        return parts[3].lower(), clean_name(parts[1]), clean_name(parts[2])
    # field | payer | plan
    if first in PAYER_FIELDS and first != "methodology" and len(parts) == 3:
        return first, clean_name(parts[1]), clean_name(parts[2])
    # too many pieces: a payer or plan name probably contains "|"
    if (first == "standard_charge" and len(parts) > 4) or (first in PAYER_FIELDS and len(parts) > 3):
        raise ValueError(f"Can't parse wide header (extra '|' in a payer or plan name?): {name!r}")
    return None


def detect_layout(columns):
    normalized = {normalize_header(c) for c in columns}
    if "payer_name" in normalized:
        return "tall"
    if any(parse_wide_header(c) for c in columns):
        return "wide"
    raise ValueError("Neither CMS v3 tall (no payer_name column) nor wide (no payer-specific columns)")

def wide_to_tall(raw):
    """One wide row per item -> one tall row per item x payer/plan."""
    parsed = {c: parse_wide_header(c) for c in raw.columns}
    shared = [c for c, p in parsed.items() if p is None]

    # group the payer-specific columns into blocks, one per (payer, plan)
    blocks = {}
    for column, p in parsed.items():
        if p:
            field, payer, plan = p
            blocks.setdefault((payer, plan), {})[field] = column

    pieces = []
    for (payer, plan), fields in blocks.items():
        missing = set(PAYER_FIELDS) - set(fields)
        if missing:
            raise ValueError(f"{payer} / {plan}: missing payer-specific columns {sorted(missing)}")
        piece = raw[shared].copy()
        piece["payer_name"] = payer
        piece["plan_name"] = plan
        for field, column in fields.items():
            piece[PAYER_FIELDS[field]] = raw[column]
        # drop items this payer/plan has nothing for
        payer_values = piece[list(PAYER_FIELDS.values())]
        has_data = (payer_values.apply(lambda s: s.str.strip() != "")).any(axis=1)
        pieces.append(piece[has_data])

    return pd.concat(pieces, ignore_index=True)

def load_charges(path):
    """Read a charge table in either layout and return it cleaned, in tall form."""
    raw = read_charges(path)
    layout = detect_layout(raw.columns)
    if layout == "wide":
        raw = wide_to_tall(raw)
    return clean_charges(raw), layout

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
    charges, layout = load_charges(path)
    print("Layout:", layout)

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
    print("\nRows per payer / plan:")
    print(charges[["payer_name", "plan_name"]].value_counts())
