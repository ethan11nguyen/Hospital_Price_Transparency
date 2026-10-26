"""Build the queryable DuckDB database from raw MRF files.

The database is a derived artifact: it is rebuilt from data/raw/ on every run.
"""
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from load_mrf import load_charges, parse_mrf_date, read_metadata

import duckdb
import pandas as pd

from load_mrf import clean_charges, read_charges, read_metadata

DB_PATH = Path("data/processed/mrf.duckdb")
FILES_TO_LOAD = [
    Path("data/raw/zsfg_mrf_downloaded_2026-09-21.csv"),
    Path("data/raw/kaiser_sf_mrf_downloaded_2026-10-25.csv"),
    Path("data/raw/cpmc_vanness_mrf_downloaded_2026-10-26.csv"),
    Path("data/raw/altabates_mrf_downloaded_2026-10-26.csv"),
]

# CMS column name -> SQL-friendly name (no pipes, so no quoting needed in SQL)
RENAME = {
    "standard_charge|gross": "gross_charge",
    "standard_charge|discounted_cash": "discounted_cash",
    "standard_charge|negotiated_dollar": "negotiated_dollar",
    "standard_charge|negotiated_percentage": "negotiated_percentage",
    "standard_charge|negotiated_algorithm": "negotiated_algorithm",
    "standard_charge|methodology": "methodology",
    "standard_charge|min": "min_negotiated",
    "standard_charge|max": "max_negotiated",
    "10th_percentile": "p10_amount",
    "90th_percentile": "p90_amount",
    "count": "count_raw",
}


def md5_of(path):
    return hashlib.md5(path.read_bytes()).hexdigest()


def build_tables(path, file_id):
    meta = read_metadata(path)
    charges, layout = load_charges(path)
    charges.insert(0, "charge_id", range(1, len(charges) + 1))
    charges.insert(0, "file_id", file_id)

    files = pd.DataFrame([{
        "file_id": file_id,
        "hospital_name": meta["hospital_name"],
        "last_updated_on": parse_mrf_date(meta["last_updated_on"]),
        "last_updated_on_raw": meta["last_updated_on"],
        "version": meta["version"],
        "layout": layout,
        "source_path": str(path),
        "md5": md5_of(path),
        "loaded_at": datetime.now(timezone.utc),
    }])

    # One row per (charge, code slot) -- works no matter how many code slots a file has
    slots = sorted({int(c.split("|")[1]) for c in charges.columns
                    if c.startswith("code|") and c.count("|") == 1})
    code_frames = []
    for i in slots:
        slot = charges[["file_id", "charge_id", f"code|{i}", f"code|{i}|type"]].copy()
        slot.columns = ["file_id", "charge_id", "code", "code_type"]
        slot["slot"] = i
        code_frames.append(slot[slot["code"].str.strip() != ""])
    codes = pd.concat(code_frames, ignore_index=True)

    code_columns = [c for c in charges.columns if c.startswith("code|")]
    charges = charges.drop(columns=code_columns).rename(columns=RENAME)
    return files, charges, codes


if __name__ == "__main__":
    results = [build_tables(path, file_id)
               for file_id, path in enumerate(FILES_TO_LOAD, start=1)]
    files_df = pd.concat([r[0] for r in results], ignore_index=True)
    charges_df = pd.concat([r[1] for r in results], ignore_index=True)
    codes_df = pd.concat([r[2] for r in results], ignore_index=True)

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))
    for name, df in [("files", files_df), ("charges", charges_df), ("codes", codes_df)]:
        con.register("tmp_df", df)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM tmp_df")
        con.unregister("tmp_df")
        print(f"{name}: {con.execute(f'SELECT count(*) FROM {name}').fetchone()[0]:,} rows")

    print("\nSanity check -- CPT 99213 by payer and setting:")
    print(con.execute("""
        SELECT c.file_id, c.payer_name, c.setting, c.gross_charge, c.negotiated_dollar, c.count_band
        FROM charges c
        JOIN codes k ON k.file_id = c.file_id AND k.charge_id = c.charge_id
        WHERE k.code_type = 'CPT' AND k.code = '99213'
        ORDER BY c.payer_name, c.setting
    """).df().to_string(index=False))

    print("\nRows per file:")
    print(con.execute("""
        SELECT f.file_id, f.hospital_name, f.layout, f.version, f.last_updated_on,
               count(*) AS charge_rows
        FROM files f JOIN charges c USING (file_id)
        GROUP BY ALL ORDER BY f.file_id
    """).df().to_string(index=False))
    con.close()
