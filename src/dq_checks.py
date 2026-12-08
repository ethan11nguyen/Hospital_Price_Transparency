"""Data-quality checks for one hospital file in data/processed/mrf.duckdb.

Runs the reviewer's seven checks (code types, payers, cash discount, share of rows with
a median, count bands, file date, diff against an earlier copy) plus the extra
checks from docs/data_quality/zsfg.md section 4 that make sense for any hospital.

It only READS the database (read_only=True) and the raw CSVs. It writes two files:
    <out>/<name>.json         every result, machine-readable
    <out>/<name>_numbers.md   the same numbers as plain tables, with the SQL beside each

Usage (from the repo root, like the scripts in src/):
    python src/dq_checks.py zsfg          # any part of the raw file name...
    python src/dq_checks.py 3             # ...or the file_id
    python src/dq_checks.py kaiser --out some/other/folder

How to read this file: every check is one function with one SQL query. The
docstring says why the check exists. `$file_id` in the SQL is filled in by DuckDB.
`coalesce(x, '') <> ''` means "x has something in it": the database stores an empty
cell as '' and a column the hospital doesn't publish at all as NULL
(docs/ASSUMPTIONS.md, 2026-10-26), and this treats both as blank.
"""
import argparse
import csv
import hashlib
import json
import textwrap
from datetime import date
from pathlib import Path

import duckdb

DB_PATH = Path("data/processed/mrf.duckdb")
DEFAULT_OUT = Path("data/processed/dq_results")      # data/ is gitignored

# Column headers in the CMS v3.0.0 CSV templates (tall and wide), used to spot extra columns.
CMS_TEMPLATE_HEADERS = {
    "description", "modifiers", "setting", "drug_unit_of_measurement", "drug_type_of_measurement",
    "standard_charge|gross", "standard_charge|discounted_cash", "payer_name", "plan_name",
    "standard_charge|negotiated_dollar", "standard_charge|negotiated_percentage",
    "standard_charge|negotiated_algorithm", "median_amount", "10th_percentile", "90th_percentile",
    "count", "standard_charge|methodology", "standard_charge|min", "standard_charge|max",
    "additional_generic_notes", "additional_payer_notes",
}


def query(con, sql, file_id):
    """Run one query for one file. Return the rows as a list of dicts (column name -> value)."""
    cursor = con.execute(sql, {"file_id": file_id})
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row)) for row in cursor.fetchall()]


# ---------------------------------------------------------------- the seven required checks

def file_identity(con, file_id):
    """Check 6, file date. Which file is this, how old was it when downloaded, which template?

    Why: every price shown to a user carries the file's date, and a stale file is itself a
    finding. CMS requires the date in YYYY-MM-DD and also accepts M/D/YYYY, so `date_is_iso`
    is informational. The download date is read from the file name (the naming rule in
    docs/ASSUMPTIONS.md), so the age does not change each time the script runs.
    """
    sql = """
        SELECT f.file_id,
               f.hospital_name,
               length(f.hospital_name) AS hospital_name_length,
               f.last_updated_on_raw,
               f.last_updated_on,
               regexp_matches(f.last_updated_on_raw, '^[0-9]{4}-[0-9]{2}-[0-9]{2}$') AS date_is_iso,
               regexp_extract(f.source_path, '([0-9]{4}-[0-9]{2}-[0-9]{2})[.]csv$', 1) AS downloaded_on,
               date_diff('day', f.last_updated_on,
                         CAST(regexp_extract(f.source_path, '([0-9]{4}-[0-9]{2}-[0-9]{2})[.]csv$', 1) AS DATE))
                   AS days_old_when_downloaded,
               f.version,
               f.layout,
               f.source_path,
               f.md5,
               (SELECT count(*) FROM charges c WHERE c.file_id = f.file_id) AS charge_rows
        FROM files f
        WHERE f.file_id = $file_id
    """
    return sql, query(con, sql, file_id)


def raw_file_header(con, file_id):
    """Check 6, continued. Read the first three lines of the raw CSV: how many columns, any extras?

    Why: the column count and any column that is not in the CMS template (hospital-created or
    optional columns) are facts about the file that the database no longer shows, because the
    loader renames and reshapes columns. This is the only check that is not SQL.
    """
    source_path = Path(query(con, "SELECT source_path FROM files WHERE file_id = $file_id", file_id)[0]["source_path"])
    if not source_path.exists():
        return "(not SQL: reads the raw CSV)", [{"problem": f"raw file not found: {source_path}"}]
    with open(source_path, newline="", encoding="utf-8-sig") as f:      # utf-8-sig drops a leading BOM
        reader = csv.reader(f)
        row1, row2, row3 = next(reader), next(reader), next(reader)
    starts_with_bom = source_path.read_bytes()[:3] == b"\xef\xbb\xbf"

    def normalize(header):                       # same rule the loader uses: trim around "|", lowercase
        return "|".join(part.strip() for part in header.split("|")).lower()

    extra, respelled = [], []
    for header in row3:
        clean = normalize(header)
        is_code_column = clean.startswith("code|")
        is_payer_column = clean.count("|") >= 2 and not is_code_column   # wide layout: payer and plan in the header
        if header != clean and not is_payer_column:
            respelled.append(header)             # spaces around "|" or capitals: allowed by CMS
        if clean not in CMS_TEMPLATE_HEADERS and not is_code_column and not is_payer_column:
            extra.append(header)
    rows = [{
        "general_data_headers_named": sum(1 for h in row1 if h.strip()),
        "general_data_values_filled": sum(1 for v in row2 if v.strip()),
        "values_under_a_blank_header": sum(1 for h, v in zip(row1, row2) if not h.strip() and v.strip()),
        "charge_columns": len(row3),
        "starts_with_utf8_bom": starts_with_bom,
        "columns_not_in_cms_template": ", ".join(extra),
        "headers_with_spaces_or_capitals": ", ".join(respelled),
    }]
    return "(not SQL: reads the first three lines of the raw CSV)", rows


def diff_against_earlier_copy(con, file_id):
    """Check 7, diff. Is every copy of this hospital's file in data/raw/ byte-identical?

    Why: hospitals republish these files. If two downloads have the same MD5 hash, nothing
    changed between the two download dates, whatever `last_updated_on` says. If the hashes
    differ, the lines that exist in only one copy are counted (not explained).
    Copies are found by file name: everything before "_mrf_" is the hospital.
    """
    loaded = query(con, "SELECT source_path, md5 FROM files WHERE file_id = $file_id", file_id)[0]
    loaded_path = Path(loaded["source_path"])
    hospital_prefix = loaded_path.name.split("_mrf_")[0]
    rows = []
    for copy in sorted(loaded_path.parent.glob(hospital_prefix + "_mrf_*.csv")):
        copy_bytes = copy.read_bytes()
        md5 = hashlib.md5(copy_bytes).hexdigest()
        row = {"copy": copy.name, "bytes": len(copy_bytes), "md5": md5,
               "identical_to_loaded_file": md5 == loaded["md5"],
               "lines_only_in_this_copy": 0, "lines_only_in_loaded_file": 0}
        if md5 != loaded["md5"] and loaded_path.exists():
            these_lines = set(copy_bytes.splitlines())
            loaded_lines = set(loaded_path.read_bytes().splitlines())
            row["lines_only_in_this_copy"] = len(these_lines - loaded_lines)
            row["lines_only_in_loaded_file"] = len(loaded_lines - these_lines)
        rows.append(row)
    return "(not SQL: MD5 hash of every copy in data/raw/)", rows


def code_types_present(con, file_id):
    """Check 1, code types. Which kinds of billing code does the file use, and in which slot?

    Why: only standard codes (CPT, HCPCS, MS-DRG, APR-DRG, APC, NDC, RC) can be matched to another
    hospital. CDM and LOCAL are internal to one hospital. A delivery can be priced as a bundle
    only if the file has DRG rows. `slots` shows which code|N columns hold each type; a slot
    number that never appears (e.g. no 4) means that column is empty.
    """
    sql = """
        SELECT code_type,
               count(DISTINCT charge_id) AS charge_rows,
               count(DISTINCT code) AS distinct_codes,
               string_agg(DISTINCT CAST(slot AS VARCHAR), ' and ' ORDER BY CAST(slot AS VARCHAR)) AS slots
        FROM codes
        WHERE file_id = $file_id
        GROUP BY code_type
        ORDER BY charge_rows DESC
    """
    return sql, query(con, sql, file_id)


def rows_without_a_standard_code(con, file_id):
    """Check 1, continued. How many charge rows can't be matched to another hospital by code?

    Why: a row with no CPT or HCPCS code (or with only CDM/LOCAL codes) describes a service in
    the hospital's own words only. The first step counts each row's codes; the second step
    counts the rows.
    """
    sql = """
        WITH per_row AS (
            SELECT c.charge_id,
                   c.description,
                   count(k.code) AS codes_on_row,
                   count(k.code) FILTER (WHERE k.code_type IN ('CPT', 'HCPCS')) AS cpt_or_hcpcs_on_row,
                   count(k.code) FILTER (WHERE k.code_type NOT IN ('CDM', 'LOCAL')) AS standard_codes_on_row
            FROM charges c
            LEFT JOIN codes k ON k.file_id = c.file_id AND k.charge_id = c.charge_id
            WHERE c.file_id = $file_id
            GROUP BY c.charge_id, c.description
        )
        SELECT count(*) AS charge_rows,
               count(*) FILTER (WHERE codes_on_row = 0) AS rows_with_no_code,
               count(*) FILTER (WHERE cpt_or_hcpcs_on_row = 0) AS rows_without_cpt_or_hcpcs,
               count(DISTINCT description) FILTER (WHERE cpt_or_hcpcs_on_row = 0) AS descriptions_without_cpt_or_hcpcs,
               count(*) FILTER (WHERE codes_on_row > 0 AND standard_codes_on_row = 0) AS rows_with_only_cdm_or_local
        FROM per_row
    """
    return sql, query(con, sql, file_id)


def payers_present(con, file_id):
    """Check 2, payers. Every payer + plan pair and how many charge rows it has.

    Why: the product compares plans, so the first question about a file is which plans it
    prices. A blank payer_name means rows with only gross/cash prices (tall files).
    """
    sql = """
        SELECT payer_name, plan_name, count(*) AS charge_rows
        FROM charges
        WHERE file_id = $file_id
        GROUP BY payer_name, plan_name
        ORDER BY charge_rows DESC, payer_name, plan_name
    """
    return sql, query(con, sql, file_id)


def payer_plan_spelling_variants(con, file_id):
    """Check 2, continued. Payer/plan names that differ only by capitals or spaces.

    Why: "HMO / PPO" and "HMO/PPO" look like one plan to a reader but are two different values
    to a GROUP BY or a join. They may be one contract entered twice, or two contracts; the
    file doesn't say, so each pair needs a decision before plans are matched across hospitals.
    """
    sql = """
        SELECT lower(replace(payer_name, ' ', '')) || ' | ' || lower(replace(plan_name, ' ', '')) AS name_without_case_or_spaces,
               count(*) AS spellings,
               string_agg(payer_name || ' | ' || plan_name, '  ;  ' ORDER BY payer_name, plan_name) AS spellings_in_file
        FROM (SELECT DISTINCT payer_name, plan_name
              FROM charges
              WHERE file_id = $file_id AND payer_name <> '')
        GROUP BY name_without_case_or_spaces
        HAVING count(*) > 1
        ORDER BY name_without_case_or_spaces
    """
    return sql, query(con, sql, file_id)


def plan_names_under_several_payers(con, file_id):
    """Check 2, continued. Plan names that appear under more than one payer.

    Why: if the same plan_name sits under two payers with different rates, a contract is
    payer_name + plan_name together. Grouping by plan_name alone would mix contracts.
    """
    sql = """
        SELECT plan_name, count(DISTINCT payer_name) AS payers_using_this_plan_name
        FROM charges
        WHERE file_id = $file_id AND plan_name <> ''
        GROUP BY plan_name
        HAVING count(DISTINCT payer_name) > 1
        ORDER BY payers_using_this_plan_name DESC, plan_name
    """
    return sql, query(con, sql, file_id)


def cash_discount(con, file_id):
    """Check 3, cash discount. Is the cash (self-pay) price ever below the gross charge?

    Why: an uninsured patient pays the discounted cash price. If it equals gross on every
    row, the file publishes no discount. Rows are charge rows, so in a tall file an item
    priced for 7 payers is counted 7 times; the shares are what matter.
    nullif(gross_charge, 0) turns a gross charge of 0 into NULL so the division can't blow up
    (CMS doesn't allow 0, but a file might contain one anyway).
    """
    sql = """
        SELECT count(*) AS charge_rows,
               count(gross_charge) AS rows_with_gross,
               count(discounted_cash) AS rows_with_cash_price,
               count(*) FILTER (WHERE discounted_cash < gross_charge) AS cash_below_gross,
               count(*) FILTER (WHERE discounted_cash = gross_charge) AS cash_equals_gross,
               count(*) FILTER (WHERE discounted_cash > gross_charge) AS cash_above_gross,
               round(100 * avg(1 - discounted_cash / nullif(gross_charge, 0)), 1) AS average_discount_pct
        FROM charges
        WHERE file_id = $file_id
    """
    return sql, query(con, sql, file_id)


def median_share(con, file_id):
    """Check 4, medians. What share of rows has a median allowed amount (and both percentiles)?

    Why: the median is what was actually paid in the last 12-15 months, the only field that
    can sanity-check a negotiated rate from inside the file. The share is given twice: of all
    rows, and of rows that name a payer (rows without a payer can't have a median).
    """
    sql = """
        SELECT count(*) AS charge_rows,
               count(median_amount) AS rows_with_median,
               count(*) FILTER (WHERE median_amount IS NOT NULL
                                  AND p10_amount IS NOT NULL
                                  AND p90_amount IS NOT NULL) AS rows_with_median_p10_p90,
               round(100.0 * count(*) FILTER (WHERE median_amount IS NOT NULL
                                                AND p10_amount IS NOT NULL
                                                AND p90_amount IS NOT NULL) / count(*), 1) AS pct_of_all_rows,
               count(*) FILTER (WHERE payer_name <> '') AS rows_with_a_payer,
               round(100.0 * count(*) FILTER (WHERE median_amount IS NOT NULL
                                                AND p10_amount IS NOT NULL
                                                AND p90_amount IS NOT NULL)
                     / count(*) FILTER (WHERE payer_name <> ''), 1) AS pct_of_payer_rows
        FROM charges
        WHERE file_id = $file_id
    """
    return sql, query(con, sql, file_id)


def median_rule_on_percentage_and_algorithm_rows(con, file_id):
    """Check 4 as a compliance check. Do percentage/algorithm rows carry the count and percentiles CMS requires?

    Why: when a rate is a percentage or an algorithm there is no dollar price to read, so CMS
    requires the count of remittances (conditional requirement 7) and the median, 10th and 90th
    percentile unless the count is "0" (requirement 8). CMS also says not to encode percentiles
    when the count is 0. For a file like Sutter's, where delivery rates are algorithm text,
    this is the meaningful median check; the plain share above is not.
    """
    sql = """
        SELECT count(*) AS percentage_or_algorithm_rows,
               count(negotiated_percentage) AS percentage_rows,
               count(*) FILTER (WHERE coalesce(negotiated_algorithm, '') <> '') AS algorithm_rows,
               count(*) FILTER (WHERE count_raw = '') AS req7_fail_count_is_blank,
               count(*) FILTER (WHERE count_raw = '0') AS count_is_0,
               count(*) FILTER (WHERE count_raw NOT IN ('', '0')) AS count_is_1_or_more,
               count(*) FILTER (WHERE median_amount IS NOT NULL
                                  AND p10_amount IS NOT NULL
                                  AND p90_amount IS NOT NULL) AS rows_with_median_p10_p90,
               count(*) FILTER (WHERE count_raw <> '0'
                                  AND (median_amount IS NULL OR p10_amount IS NULL OR p90_amount IS NULL))
                   AS req8_fail_percentile_missing,
               count(*) FILTER (WHERE count_raw = '0' AND median_amount IS NOT NULL) AS median_although_count_is_0
        FROM charges
        WHERE file_id = $file_id
          AND (negotiated_percentage IS NOT NULL OR coalesce(negotiated_algorithm, '') <> '')
    """
    return sql, query(con, sql, file_id)


def count_bands(con, file_id):
    """Check 5, count bands. How many rows have no, few (1-10) or many (11+) claims behind the median?

    Why: The reviewer's brief asks for the count as none/few/many beside every median. "0" and
    blank are both "none" but mean different things (0 = the hospital says there were no
    claims; blank = it says nothing), so they are also counted separately. `missing_median`
    shows whether missing medians line up with the "none" band. `invalid` would mean a count
    that is not one of the values CMS allows.
    """
    sql = """
        SELECT count_band,
               count(*) AS charge_rows,
               round(100.0 * count(*) / (SELECT count(*) FROM charges WHERE file_id = $file_id), 1) AS pct_of_rows,
               count(*) FILTER (WHERE count_raw = '0') AS count_is_0,
               count(*) FILTER (WHERE count_raw = '') AS count_is_blank,
               count(*) FILTER (WHERE median_amount IS NULL) AS missing_median
        FROM charges
        WHERE file_id = $file_id
        GROUP BY count_band
        ORDER BY charge_rows DESC
    """
    return sql, query(con, sql, file_id)


def notes_by_count_kind(con, file_id):
    """Check 5, continued. Do rows with a count of 0 explain themselves in the notes?

    Why: CMS conditional requirement 9: a count of "0" needs an explanation in the notes.
    The script can only see whether a note exists, not whether it explains anything, so the
    most common note is printed for a human to read.
    """
    sql = """
        SELECT CASE WHEN count_raw = '0' THEN 'count is 0'
                    WHEN count_raw = ''  THEN 'count is blank'
                    ELSE 'count is 1 or more' END AS count_kind,
               count(*) AS charge_rows,
               count(*) FILTER (WHERE note <> '') AS rows_with_a_note,
               count(DISTINCT note) FILTER (WHERE note <> '') AS distinct_notes,
               mode(note) FILTER (WHERE note <> '') AS most_common_note
        FROM (SELECT count_raw,
                     trim(coalesce(additional_generic_notes, '') || ' ' || coalesce(additional_payer_notes, '')) AS note
              FROM charges
              WHERE file_id = $file_id)
        GROUP BY count_kind
        ORDER BY count_kind
    """
    return sql, query(con, sql, file_id)


# ---------------------------------------------------------------- extra checks (zsfg.md section 4)

def min_max_vs_cms_definition(con, file_id):
    """Do the published min and max match the CMS definition?

    Why: CMS defines min/max as the lowest and highest negotiated dollar amount for an item
    across all payers. Some hospitals fill them per row instead (ZSFG copies the gross charge
    into max). If so, the columns can't be used and ranges must be computed from the rates.
    An "item" here is: same codes, description, setting, billing class and modifiers.
    Step 1 (k) glues each row's codes into one text. Step 2 (x) puts every row next to the
    true min and max of its item. Step 3 counts.
    `rows_where_item_repeats_for_a_payer` is a warning light: if the same payer has two rows
    for one "item", the item definition is too coarse there and the comparison is unreliable
    for those rows.
    """
    sql = """
        WITH k AS (
            SELECT file_id, charge_id,
                   string_agg(code_type || ':' || code, ',' ORDER BY slot) AS codes
            FROM codes
            WHERE file_id = $file_id
            GROUP BY file_id, charge_id
        ),
        x AS (
            SELECT c.*,
                   max(c.negotiated_dollar) OVER (
                       PARTITION BY k.codes, c.description, c.setting, c.billing_class, c.modifiers) AS true_max,
                   min(c.negotiated_dollar) OVER (
                       PARTITION BY k.codes, c.description, c.setting, c.billing_class, c.modifiers) AS true_min,
                   count(*) OVER (
                       PARTITION BY k.codes, c.description, c.setting, c.billing_class, c.modifiers,
                                    c.payer_name, c.plan_name) AS rows_for_this_payer
            FROM charges c
            LEFT JOIN k ON k.file_id = c.file_id AND k.charge_id = c.charge_id
            WHERE c.file_id = $file_id
        )
        SELECT count(negotiated_dollar) AS rows_with_negotiated_dollar,
               count(max_negotiated) AS rows_with_published_max,
               count(*) FILTER (WHERE abs(max_negotiated - true_max) < 0.005) AS published_max_is_true_max,
               count(*) FILTER (WHERE abs(min_negotiated - true_min) < 0.005) AS published_min_is_true_min,
               count(*) FILTER (WHERE max_negotiated = gross_charge) AS max_equals_own_gross,
               count(*) FILTER (WHERE max_negotiated <> gross_charge
                                  AND max_negotiated = negotiated_dollar) AS max_equals_own_rate_not_gross,
               count(*) FILTER (WHERE min_negotiated = negotiated_dollar) AS min_equals_own_rate,
               count(*) FILTER (WHERE min_negotiated <> negotiated_dollar
                                  AND min_negotiated = gross_charge) AS min_equals_own_gross_not_rate,
               count(*) FILTER (WHERE min_negotiated > max_negotiated) AS min_above_max,
               count(*) FILTER (WHERE rows_for_this_payer > 1) AS rows_where_item_repeats_for_a_payer
        FROM x
    """
    return sql, query(con, sql, file_id)


def negotiated_above_gross(con, file_id):
    """How many rows have a negotiated rate higher than the gross (list) charge?

    Why: people assume the chargemaster price is a ceiling. If negotiated > gross on many
    rows, either it is not a ceiling at this hospital or one of the two columns is wrong,
    and "discount off list price" can't be shown without checking.
    """
    sql = """
        SELECT count(*) FILTER (WHERE negotiated_dollar IS NOT NULL AND gross_charge IS NOT NULL) AS rows_with_both,
               count(*) FILTER (WHERE negotiated_dollar > gross_charge) AS negotiated_above_gross,
               round(max(negotiated_dollar / gross_charge), 1) AS largest_ratio
        FROM charges
        WHERE file_id = $file_id
    """
    return sql, query(con, sql, file_id)


def revenue_code_lengths(con, file_id):
    """How are revenue codes written: 3 digits, 4 digits, or both?

    Why: revenue codes are 4 digits with a leading zero (0450). Some systems drop the zero
    (450). Mixed lengths split one category in two in any GROUP BY or join.
    """
    sql = """
        SELECT length(code) AS digits,
               count(DISTINCT code) AS distinct_codes,
               count(*) AS code_rows
        FROM codes
        WHERE file_id = $file_id AND code_type = 'RC'
        GROUP BY length(code)
        ORDER BY digits
    """
    return sql, query(con, sql, file_id)


def revenue_codes_stored_two_ways(con, file_id):
    """How many revenue codes appear both with and without the leading zero (260 and 0260)?

    Why: these are the codes that would actually be split in two. The query lists each
    distinct code once (rc), then pairs every code with any *different* code that becomes the
    same once both are left-padded to 4 digits. Each colliding pair is counted once, from its
    shorter member. The length test matters: lpad() also CUTS a text longer than 4 characters
    down to 4, so without it a 5-character code could falsely match a 4-digit one.
    """
    sql = """
        WITH rc AS (
            SELECT DISTINCT code
            FROM codes
            WHERE file_id = $file_id AND code_type = 'RC'
        )
        SELECT count(*) AS codes_stored_both_ways
        FROM rc AS short_code
        JOIN rc AS long_code
          ON lpad(short_code.code, 4, '0') = long_code.code
         AND length(short_code.code) < 4
    """
    return sql, query(con, sql, file_id)


def local_codes_shaped_like_cpt(con, file_id):
    """Are codes typed LOCAL really internal codes, or standard codes with the wrong label?

    Why: LOCAL means "hospital-internal". A LOCAL code with 5 digits looks like a CPT code.
    The join looks on the same row for the same code in another slot: if it is there under a
    standard type, the LOCAL entry is a duplicate and adds nothing; if it is not, the code
    may be a mislabeled CPT and needs a person to look.
    """
    sql = """
        SELECT k.slot,
               regexp_matches(k.code, '^[0-9]{5}$') AS five_digits_like_cpt,
               count(DISTINCT k.charge_id) AS charge_rows,
               count(DISTINCT k.code) AS distinct_codes,
               count(DISTINCT k.charge_id) FILTER (WHERE other.code IS NOT NULL) AS rows_with_same_code_in_another_slot,
               string_agg(DISTINCT other.code_type, ', ') AS type_in_the_other_slot
        FROM codes k
        LEFT JOIN codes other
          ON other.file_id = k.file_id
         AND other.charge_id = k.charge_id
         AND other.slot <> k.slot
         AND other.code = k.code
        WHERE k.file_id = $file_id AND k.code_type = 'LOCAL'
        GROUP BY k.slot, five_digits_like_cpt
        ORDER BY k.slot, five_digits_like_cpt
    """
    return sql, query(con, sql, file_id)


def duplicate_rows(con, file_id):
    """Are any charge rows identical in every column and every code?

    Why: exact duplicates would double-count rows in every other check and usually mean an
    export problem. `c.* EXCLUDE (charge_id)` is every column except the row number, and
    GROUP BY ALL groups by all of them, so `copies` is how many times that exact row occurs.
    """
    sql = """
        WITH k AS (
            SELECT file_id, charge_id,
                   string_agg(code_type || ':' || code, ',' ORDER BY slot) AS codes
            FROM codes
            WHERE file_id = $file_id
            GROUP BY file_id, charge_id
        ),
        identical AS (
            SELECT c.* EXCLUDE (charge_id), k.codes, count(*) AS copies
            FROM charges c
            LEFT JOIN k ON k.file_id = c.file_id AND k.charge_id = c.charge_id
            WHERE c.file_id = $file_id
            GROUP BY ALL
        )
        SELECT count(*) FILTER (WHERE copies > 1) AS sets_of_identical_rows,
               coalesce(sum(copies - 1) FILTER (WHERE copies > 1), 0) AS surplus_rows
        FROM identical
    """
    return sql, query(con, sql, file_id)


def methodology_counts(con, file_id):
    """How is each rate set (case rate, fee schedule, per diem, percent of charges, other)?

    Why: the methodology decides the fallback tier (case rate = tier 1, per diem = tier 2) and
    whether a dollar amount means "per stay", "per day" or "per item". The other columns show
    what kind of rate each methodology actually carries in this file. A blank methodology is
    normal on rows that have no payer.
    """
    sql = """
        SELECT methodology,
               methodology IN ('', 'case rate', 'fee schedule', 'percent of total billed charges',
                               'per diem', 'other') AS is_cms_value_or_blank,
               count(*) AS charge_rows,
               count(negotiated_dollar) AS with_dollar,
               count(negotiated_percentage) AS with_percentage,
               count(*) FILTER (WHERE coalesce(negotiated_algorithm, '') <> '') AS with_algorithm,
               count(*) FILTER (WHERE negotiated_dollar IS NULL
                                  AND negotiated_percentage IS NULL
                                  AND coalesce(negotiated_algorithm, '') = '') AS with_no_rate
        FROM charges
        WHERE file_id = $file_id
        GROUP BY methodology
        ORDER BY charge_rows DESC
    """
    return sql, query(con, sql, file_id)


def setting_and_billing_class_counts(con, file_id):
    """Rows by setting (inpatient / outpatient / both) and billing class (facility / professional / both).

    Why: a delivery is an inpatient stay, and the product compares facility cost only. If
    professional fees are missing, the file can't show a patient's total cost. billing_class
    is optional, so NULL means the hospital doesn't publish the column.
    """
    sql = """
        SELECT setting,
               setting IN ('inpatient', 'outpatient', 'both') AS setting_is_cms_value,
               billing_class,
               count(*) AS charge_rows
        FROM charges
        WHERE file_id = $file_id
        GROUP BY setting, billing_class
        ORDER BY charge_rows DESC
    """
    return sql, query(con, sql, file_id)


def non_ascii_text(con, file_id):
    """Rows whose description (or notes) contain characters outside plain ASCII.

    Why: accented letters or symbols in a hospital price list are usually an encoding
    accident (a special space or dash that was converted badly). They make two labels that
    look the same compare as different. [^[:ascii:]] means "any character that is not ASCII".
    """
    sql = """
        SELECT count(*) FILTER (WHERE regexp_matches(description, '[^[:ascii:]]')) AS rows_with_non_ascii_description,
               count(DISTINCT description) FILTER (WHERE regexp_matches(description, '[^[:ascii:]]')) AS distinct_descriptions,
               min(description) FILTER (WHERE regexp_matches(description, '[^[:ascii:]]')) AS example_description,
               count(*) FILTER (WHERE regexp_matches(
                   coalesce(additional_generic_notes, '') || coalesce(additional_payer_notes, ''),
                   '[^[:ascii:]]')) AS rows_with_non_ascii_notes
        FROM charges
        WHERE file_id = $file_id
    """
    return sql, query(con, sql, file_id)


def filled_cells_by_column(con, file_id):
    """For every column: on how many rows does it hold a value?

    Why: a quick profile. It shows columns that are never used, which rate fields a hospital
    relies on (dollar vs percentage vs algorithm), and hospital-specific columns. A result of
    None means the hospital's file doesn't have that column at all.
    """
    sql = """
        SELECT count(*) AS charge_rows,
               count(*) FILTER (WHERE coalesce(description, '') <> '') AS description,
               count(*) FILTER (WHERE coalesce(modifiers, '') <> '') AS modifiers,
               count(*) FILTER (WHERE coalesce(setting, '') <> '') AS setting,
               count(*) FILTER (WHERE coalesce(drug_unit_of_measurement, '') <> '') AS drug_unit_of_measurement,
               count(*) FILTER (WHERE coalesce(drug_type_of_measurement, '') <> '') AS drug_type_of_measurement,
               count(gross_charge) AS gross_charge,
               count(discounted_cash) AS discounted_cash,
               count(*) FILTER (WHERE coalesce(payer_name, '') <> '') AS payer_name,
               count(*) FILTER (WHERE coalesce(plan_name, '') <> '') AS plan_name,
               count(negotiated_dollar) AS negotiated_dollar,
               count(negotiated_percentage) AS negotiated_percentage,
               count(*) FILTER (WHERE coalesce(negotiated_algorithm, '') <> '') AS negotiated_algorithm,
               count(median_amount) AS median_amount,
               count(p10_amount) AS p10_amount,
               count(p90_amount) AS p90_amount,
               count(*) FILTER (WHERE coalesce(count_raw, '') <> '') AS count_raw,
               count(*) FILTER (WHERE coalesce(methodology, '') <> '') AS methodology,
               count(min_negotiated) AS min_negotiated,
               count(max_negotiated) AS max_negotiated,
               count(*) FILTER (WHERE coalesce(additional_generic_notes, '') <> '') AS additional_generic_notes,
               -- optional or hospital-specific columns: NULL on every row = the file has no such column
               CASE WHEN count(billing_class) > 0
                    THEN count(*) FILTER (WHERE billing_class <> '') END AS billing_class,
               CASE WHEN count(contract_internal) > 0
                    THEN count(*) FILTER (WHERE contract_internal <> '') END AS contract_internal,
               CASE WHEN count(additional_payer_notes) > 0
                    THEN count(*) FILTER (WHERE additional_payer_notes <> '') END AS additional_payer_notes,
               CASE WHEN count(modifier) > 0
                    THEN count(*) FILTER (WHERE modifier <> '') END AS modifier
        FROM charges
        WHERE file_id = $file_id
    """
    one_row = query(con, sql, file_id)[0]
    charge_rows = one_row.pop("charge_rows")
    rows = [{"column": column,
             "rows_with_a_value": filled,
             "rows_blank": None if filled is None else charge_rows - filled}
            for column, filled in one_row.items()]
    return sql, rows


def algorithm_text_reuse(con, file_id):
    """Is the algorithm text specific to each item, or one contract text pasted on many rows?

    Why: at Sutter the same contract text (with the C-section and the vaginal case rate) sits
    on every DRG row, so the file itself does not say which rate goes with which DRG. Few
    distinct texts across many rows is the sign of that pattern.
    """
    sql = """
        SELECT count(*) AS algorithm_rows,
               count(DISTINCT negotiated_algorithm) AS distinct_texts,
               count(DISTINCT payer_name || ' | ' || plan_name) AS payer_plans_with_algorithm_rows,
               max(length(negotiated_algorithm)) AS longest_text_in_characters
        FROM charges
        WHERE file_id = $file_id AND coalesce(negotiated_algorithm, '') <> ''
    """
    return sql, query(con, sql, file_id)


def cms_rate_requirements(con, file_id):
    """CMS conditional requirements 1, 4, 5, 6 and 9, plus the two value rules, as row counts.

    Why: these are the "if this is filled in, that must be too" rules from the CMS v3.0 CSV
    data dictionary. A count above 0 is a finding about the file, not a ruling: only CMS
    decides what is a deficiency. Requirements 7 and 8 are in the median check above.
    The inner query adds three yes/no helper columns to every row; the outer query counts.
      has_rate       a negotiated dollar, percentage or algorithm is present
      modifier_only  the row has a modifier but no billing code (CMS requirement 11 lets such
                     rows carry just a description and a note, so they are counted apart
                     from real failures of requirements 1 and 5)
      note           the two notes fields joined together
    Requirement 1's second half only applies to tall files (wide files have no payer column).
    """
    sql = """
        SELECT count(*) FILTER (WHERE has_rate AND (payer_name = '' OR plan_name = '' OR methodology = ''))
                   AS req1_rate_without_payer_plan_or_methodology,
               count(*) FILTER (WHERE layout = 'tall' AND NOT has_rate AND NOT modifier_only
                                  AND (payer_name <> '' OR plan_name <> ''))
                   AS req1_payer_without_rate,
               count(*) FILTER (WHERE layout = 'tall' AND NOT has_rate AND modifier_only
                                  AND (payer_name <> '' OR plan_name <> ''))
                   AS req1_payer_without_rate_modifier_only_rows,
               count(*) FILTER (WHERE methodology = 'other' AND note = '') AS req4_other_without_note,
               count(*) FILTER (WHERE NOT has_rate AND NOT modifier_only
                                  AND gross_charge IS NULL AND discounted_cash IS NULL)
                   AS req5_no_charge_of_any_kind,
               count(*) FILTER (WHERE NOT has_rate AND modifier_only
                                  AND gross_charge IS NULL AND discounted_cash IS NULL)
                   AS req5_no_charge_modifier_only_rows,
               count(*) FILTER (WHERE negotiated_dollar IS NOT NULL
                                  AND (min_negotiated IS NULL OR max_negotiated IS NULL))
                   AS req6_dollar_without_min_or_max,
               count(*) FILTER (WHERE count_raw = '0' AND note = '') AS req9_count_0_without_note,
               count(*) FILTER (WHERE gross_charge <= 0 OR discounted_cash <= 0 OR negotiated_dollar <= 0
                                   OR negotiated_percentage <= 0 OR median_amount <= 0 OR p10_amount <= 0
                                   OR p90_amount <= 0 OR min_negotiated <= 0 OR max_negotiated <= 0)
                   AS rows_with_a_zero_or_negative_number,
               count(*) FILTER (WHERE count_band = 'invalid') AS rows_with_invalid_count_value
        FROM (SELECT c.*,
                     f.layout,
                     (c.negotiated_dollar IS NOT NULL OR c.negotiated_percentage IS NOT NULL
                      OR coalesce(c.negotiated_algorithm, '') <> '') AS has_rate,
                     (coalesce(c.modifiers, '') <> ''
                      AND NOT EXISTS (SELECT 1 FROM codes k
                                      WHERE k.file_id = c.file_id AND k.charge_id = c.charge_id)) AS modifier_only,
                     trim(coalesce(c.additional_generic_notes, '') || ' ' || coalesce(c.additional_payer_notes, '')) AS note
              FROM charges c
              JOIN files f ON f.file_id = c.file_id
              WHERE c.file_id = $file_id)
    """
    return sql, query(con, sql, file_id)


def cms_code_requirements(con, file_id):
    """CMS conditional requirements 3, 10 and 12, and the code-type value rule, as counts.

    Why: a code needs a code type (3); a drug identified by NDC needs its unit and type of
    measurement (10); drug unit and drug type come as a pair (12). Each line is its own small
    count. Limit: the loader keeps a code slot only when the code is filled in, so "type
    without a code" can't be seen from the database.
    """
    sql = """
        SELECT (SELECT count(*) FROM codes
                WHERE file_id = $file_id AND code_type = '') AS req3_code_without_type,
               (SELECT count(*) FROM codes
                WHERE file_id = $file_id AND code_type <> ''
                  AND code_type NOT IN ('CPT', 'NDC', 'HCPCS', 'RC', 'ICD', 'DRG', 'MS-DRG', 'R-DRG', 'S-DRG',
                                        'APS-DRG', 'AP-DRG', 'APR-DRG', 'APC', 'LOCAL', 'EAPG', 'HIPPS', 'CDT',
                                        'CDM', 'TRIS-DRG', 'CMG', 'MS-LTC-DRG')) AS codes_with_a_type_cms_does_not_list,
               (SELECT count(DISTINCT c.charge_id)
                FROM charges c
                JOIN codes k ON k.file_id = c.file_id AND k.charge_id = c.charge_id
                WHERE c.file_id = $file_id AND k.code_type = 'NDC'
                  AND (coalesce(c.drug_unit_of_measurement, '') = ''
                       OR coalesce(c.drug_type_of_measurement, '') = '')) AS req10_ndc_rows_without_drug_unit_or_type,
               (SELECT count(*) FROM charges
                WHERE file_id = $file_id
                  AND (coalesce(drug_unit_of_measurement, '') <> '')
                      <> (coalesce(drug_type_of_measurement, '') <> '')) AS req12_only_one_of_drug_unit_and_type
    """
    return sql, query(con, sql, file_id)


# The order here is the order of the report.
CHECKS = [
    file_identity, raw_file_header, diff_against_earlier_copy,              # checks 6 and 7
    code_types_present, rows_without_a_standard_code,                       # check 1
    payers_present, payer_plan_spelling_variants, plan_names_under_several_payers,   # check 2
    cash_discount,                                                          # check 3
    median_share, median_rule_on_percentage_and_algorithm_rows,             # check 4
    count_bands, notes_by_count_kind,                                       # check 5
    min_max_vs_cms_definition, negotiated_above_gross,
    revenue_code_lengths, revenue_codes_stored_two_ways, local_codes_shaped_like_cpt,
    duplicate_rows, methodology_counts, setting_and_billing_class_counts,
    non_ascii_text, filled_cells_by_column, algorithm_text_reuse,
    cms_rate_requirements, cms_code_requirements,
]


# ---------------------------------------------------------------- running and writing

def find_file(con, identifier):
    """Turn 'zsfg', 'kaiser', 'cpmc', 'altabates' or a file_id into (file_id, output name)."""
    if identifier.isdigit():
        # a number means the file_id and nothing else (otherwise "1" would also match
        # every file name that contains a 1, such as ..._2026-10-25.csv)
        matches = con.execute("SELECT file_id, source_path FROM files WHERE file_id = ?",
                              [int(identifier)]).fetchall()
    else:
        matches = con.execute(
            "SELECT file_id, source_path FROM files "
            "WHERE lower(source_path) LIKE '%' || lower(?) || '%' ORDER BY file_id", [identifier]).fetchall()
    if len(matches) != 1:
        known = con.execute("SELECT file_id, source_path FROM files ORDER BY file_id").fetchall()
        raise SystemExit(f"{identifier!r} matches {len(matches)} files; it must match exactly one. Known files: {known}")
    file_id, source_path = matches[0]
    return file_id, Path(source_path).name.split("_mrf_")[0]


def markdown_table(rows):
    if not rows:
        return "*(no rows)*\n"
    columns = list(rows[0])

    def cell(value):
        if value is None:
            return ""
        if isinstance(value, int) and not isinstance(value, bool):
            return f"{value:,}"
        return str(value).replace("|", "\\|").replace("\n", " ")

    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    lines += ["| " + " | ".join(cell(row[c]) for c in columns) + " |" for row in rows]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Data-quality checks for one hospital file.")
    parser.add_argument("hospital", help="file_id, or any part of the raw file name (zsfg, kaiser, cpmc, altabates)")
    parser.add_argument("--db", default=str(DB_PATH))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args()

    con = duckdb.connect(args.db, read_only=True)      # read-only: this script can never change the database
    file_id, name = find_file(con, args.hospital)

    results = []
    for check in CHECKS:
        sql, rows = check(con, file_id)
        results.append({"check": check.__name__, "why": " ".join(check.__doc__.split()),
                        "sql": textwrap.dedent(sql).strip(), "rows": rows})
        print(f"{check.__name__}: {len(rows)} row(s)")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {"hospital": name, "file_id": file_id, "database": args.db,
              "run_on": date.today().isoformat(), "checks": results}
    (out / f"{name}.json").write_text(json.dumps(report, indent=2, default=str))

    md = [f"# DQ check numbers: {name} (file_id {file_id})", "",
          f"Generated by `src/dq_checks.py {args.hospital}` on {date.today().isoformat()} from `{args.db}`. "
          "Numbers only, no interpretation.", ""]
    for r in results:
        md += [f"## {r['check']}", "", r["why"], "", "```sql", r["sql"], "```", "", markdown_table(r["rows"])]
    (out / f"{name}_numbers.md").write_text("\n".join(md))
    print(f"\nWrote {out / (name + '.json')} and {out / (name + '_numbers.md')}")


if __name__ == "__main__":
    main()
