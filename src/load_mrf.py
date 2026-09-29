"""Load a hospital price-transparency MRF (CMS v3.0 CSV template).

Part 1: read the file faithfully -- no type conversion or cleaning yet.
"""
from pathlib import Path

import pandas as pd

RAW_FILE = Path("data/raw/zsfg_mrf_downloaded_2026-09-21.csv")


def read_metadata(path):
    """Rows 1-2: file-level info (hospital name, last_updated_on, ...)."""
    meta = pd.read_csv(path, nrows=1, dtype=str, keep_default_na=False)
    return meta.iloc[0].to_dict()


def read_charges(path):
    """Row 3 = column names, rows 4+ = one charge per row."""
    return pd.read_csv(path, skiprows=2, dtype=str, keep_default_na=False)


if __name__ == "__main__":
    meta = read_metadata(RAW_FILE)
    charges = read_charges(RAW_FILE)

    print("=== Metadata ===")
    for key, value in meta.items():
        print(f"{key[:60]}: {value}")

    print("\n=== Charges ===")
    print("shape:", charges.shape)
    print("columns:", list(charges.columns))
    print("\nCount values (raw):")
    print(charges["Count"].value_counts().head(8))
