# Data Quality Report — CPMC Van Ness Campus (Sutter Health)

> **Status:** Updated 2026-12-05. Numbers produced by `src/dq_checks.py cpmc` (26 checks) from the 2026-10-26 file,
> plus read-only queries for the file-specific findings (key ones in the appendix). Checked against the CMS v3.0 CSV data dictionary.

## 1. File identity

| Field | Value |
|---|---|
| Hospital | California Pacific Medical Center- Van Ness Campus (as written, 50 characters) |
| Source | Sutter Health `cms-hpt.txt` (https://www.sutterhealth.org/cms-hpt.txt) → `mrf-url` for this location |
| Downloaded | 2026-10-26 (`data/raw/cpmc_vanness_mrf_downloaded_2026-10-26.csv`) |
| `last_updated_on` | 2026-04-01 (208 days old when downloaded) |
| Template version | 3.0.0 (self-reported), CSV **tall** format |
| Size | 43,767 charge rows × 29 columns |
| MD5 | `62697768ae13b7d8c9f45e76f8190654` |
| Date format | YYYY-MM-DD, as CMS asks |

**Diff against earlier copy:** byte-identical (same MD5) to the copy downloaded 2026-11-13. The file was not
republished between 2026-10-26 and 2026-11-13 (18 days), and is still dated April 2026.

## 2. Summary

- Delivery prices for commercial plans are published **only as text**: each payer's contract terms, including a
  C-section and a vaginal case rate, sit in `negotiated_algorithm`, identical on every DRG row, with the dollar
  field blank. Which DRGs each rate applies to is not stated (see §5 and the three-rate finding).
- The four Medi-Cal plans' inpatient rows point to **Washington State's** Medicaid site.
- No cash discount: cash equals gross on every row that has either.
- Mechanically passes CMS's median/count rules, but 17,554 of 19,131 algorithm rows (92%) report a count of 0.
- Coding needs cleanup before cross-hospital use: CPT codes typed `HCPCS`, 2-digit MS-DRGs, mixed revenue-code
  padding.

## 3. Required checks

### 3.1 Code types present

| Code type | Rows | Distinct codes |
|---|---:|---:|
| MS-DRG | 19,402 | 824 |
| HCPCS | 17,866 | 4,099 |
| CDM (chargemaster) | 14,200 | 4,014 |
| RC (revenue code) | 13,967 | 136 |
| NDC | 6,253 | 4,402 |
| APC | 2,688 | 128 |
| CPT / APR-DRG / LOCAL | **0** | 0 |

- 546 rows have no code at all; all are modifier rows (a payer and a modifier, no rate), which CMS allows.
- CPT codes are typed `HCPCS` (§4.4).

### 3.2 Payers present

- 21 payer/plan pairs, plus 14,200 rows with no payer. In this file's layout the gross and cash prices sit on
  their own payer-less rows; the 29,567 payer rows carry no gross charge.
- Every payer/plan pair has rows for the delivery DRGs.
- Aetna appears as both `HMO / PPO` and `HMO/PPO`, 1,487 rows each, with the same delivery text. Treat as one
  contract only after checking that the rates match item by item.
- Plans are written as product types (`HMO/PPO`, `Individual`, `Medi-Cal`, `Medicare Adv_ HMO / PPO`,
  `SFHSS`), not named products.

### 3.3 Cash discount

**None published.** `discounted_cash` equals `gross_charge` on all 14,200 rows that have either (0 rows below gross).

### 3.4 Share of rows with a median

- 1,577 of 43,767 rows (**3.6%**) have `median_amount`, `10th_percentile` and `90th_percentile`. Measured
  against the 29,567 rows that name a payer (the only rows that can have one), it is 5.3%.
- CMS requires a count where the rate is a percentage or algorithm, and a median and percentiles when that
  count is above 0. All 19,131 algorithm rows have a count (0 fail), and all 1,577 with a count above 0 have a
  median and both percentiles (0 fail). There are no percentage rows.
- **But 17,554 of the 19,131 algorithm rows (92%) report a count of `0`.** The file passes the rule because
  almost no algorithm rows have claims behind them.

### 3.5 Count bands

| Band | Raw values | Rows | Share |
|---|---|---:|---:|
| none | `0` (17,554) or blank (24,636) | 42,190 | 96.4% |
| few | `1 through 10` | 1,312 | 3.0% |
| many | 11 or more | 265 | 0.6% |

- All 17,554 `0` rows carry "No services performed during 15-month lookback period." CMS asks for an explanation
  when the count is 0 (requirement 9); this sentence says why there is no median, not what the contract is.

## 4. Additional findings

### 4.1 Medi-Cal rows link to Washington State's Medicaid site

3,644 rows across the 4 Medi-Cal payers (Anthem, Health Net, Health Plan of San Mateo, San Francisco Health
Plan; 911 rows each) say the payer "leverages state specific Medicaid payment methodology" and link to
`https://www.hca.wa.gov/…/hospital-reimbursement`, Washington's Health Care Authority. 0 rows link to California's
`dhcs.ca.gov`. Alta Bates's file, from the same health system, links the same sentence to `dhcs.ca.gov` (2,105
rows). *(Inference: a copy error. The file can't say why.)* For the product, this means no Medi-Cal delivery
price can be read from this file.

### 4.2 `min` / `max` follow the CMS definition

On all 9,890 rows with a dollar rate, the published min and max equal the true lowest and highest negotiated
dollar amount across payers for that item. This passes, unlike ZSFG.

### 4.3 Negotiated rate vs. gross charge: not checkable per row

Payer rows carry no gross charge (it sits on separate payer-less rows), so "negotiated above gross" can't be read
row by row. Not checked; it would need an item-level match first.

### 4.4 Code formatting

- **Revenue codes:** 129 codes with 3 digits (7,714 rows), 7 with 4 digits (6,253 rows); 2 codes are stored both
  ways. Left-pad to 4 digits.
- **MS-DRG codes:** 38 codes are written with 2 digits (229 rows), and all 38 also exist in 3-digit form
  (e.g. `20` and `020`). Left-pad to 3 digits.
- **CPT codes typed HCPCS:** 2,589 five-digit numeric codes (9,896 code rows) are typed `HCPCS`. CPT is HCPCS
  Level I, so this is valid, but ZSFG types the same kind of code `CPT`. Match on the code, not on code type + code.

### 4.5 Case rates written as text

7,830 rows (10 payer/plans) carry `Case Rate: <number>` inside `negotiated_algorithm`, and the dollar field is blank
on all 7,830. The row-1 attestation (answered `true`) says the hospital "has included all payer-specific negotiated
charges in dollars that can be expressed as a dollar amount." Whether a case rate subject to "lesser than charges"
and a stop-loss threshold can be "expressed as a dollar amount" is CMS's call; the report states the fact.

### 4.6 Methodology, setting and billing class

| Methodology | Rows |
|---|---:|
| other | 19,131 (all carry algorithm text) |
| fee schedule | 9,890 (all carry a dollar rate) |
| blank | 14,746 (14,200 payer-less rows + 546 modifier rows) |

- Setting: inpatient 28,005 · outpatient 15,216 · both 546. Billing class: all `facility`.
- The 19,131 algorithm rows reuse 26 distinct contract texts.
- 2,717 item/payer groups have exactly two rows: one dollar row and one text row. Anyone counting "rows per plan"
  should know this.

### 4.7 Text, duplicates and CMS rules

- No non-ASCII text; no identical rows.
- 0 rows fail CMS conditional requirements 1, 3, 4, 5, 6, 9, 10 or 12; no zero or negative values; no invalid counts.
- The hospital name is exactly 50 characters and written "Center- Van Ness" with no space before the hyphen.
  With the space it would be 51. See the Alta Bates report §4.1.

### 4.8 The third rate's number appears elsewhere in the file

Blue Shield HMO/PPO's `fee schedule` dollar rate for MS-DRG 493 (an orthopedic DRG) is **$54,209**, the same number
as Blue Shield's third delivery rate in its TiC files. It appears nowhere in the delivery text. What this means is
not established; it belongs with the open question on the third rate's source (`ASSUMPTIONS.md`).

## 5. Maternity-related lines (first use case)

The nine delivery MS-DRGs (783–788, 805–807) have 189 payer rows (9 DRGs × 21 payer/plans). None has a dollar rate.

**Commercial and individual plans (90 rows, 10 payer/plans):** each payer's DRG rows carry one contract text,
identical on all nine DRGs, containing a C-section and a "Normal Vaginal Delivery" case rate:

| Payer | Plan | C-section case rate | Vaginal case rate |
|---|---|---:|---:|
| Aetna | HMO/PPO (two spellings) | 31,995 | 20,635 |
| Blue Shield | HMO/PPO | 33,176 | 21,469 |
| Blue Shield | Individual | 25,565 | 16,544 |
| Blue Shield | SFHSS | 27,346 | 17,695 |
| Chinese Community Health Plan | HMO, Individual | 17,183 | 11,114 |
| Cigna | HMO/PPO | 34,892 | 22,790 |
| Health Net | HMO/PPO | 29,804 | 19,386 |
| United | HMO / PPO | 29,174 | 18,918 |

- The text doesn't say which DRGs each rate covers. For Blue Shield, its own TiC files show a third rate for
  complicated C-sections and other delivery DRGs (`docs/ASSUMPTIONS.md`), so mapping these two numbers onto
  nine DRGs is an assumption, not something this file states.
- Aetna's text also lists a "Normal Newborn-Case Rate" equal to its vaginal rate (open question in `ASSUMPTIONS.md`).
- Anthem HMO/PPO and Anthem Individual list per diems but **no delivery case rate**.
- **Medicare Advantage (5 plans):** text "MSDRG Base Rate: 100% of Medicare", no dollar.
- **Medi-Cal (4 plans):** the Washington State link (§4.1), no dollar.
- **Medians on delivery rows:** 65 of 189 rows have one. Blue Shield SFHSS's median for MS-DRGs 806 and 807 is
  **$200** (10th = 90th = $200, count "1 through 10") against a vaginal case rate of $17,695. A median that low for an
  inpatient delivery is implausible as a full payment; the file doesn't explain it.

## 6. What this file can and can't answer

| Question | Answer? | Why |
|---|---|---|
| What does payer X pay for an item with a dollar rate? | **Yes** | 9,890 fee-schedule rows |
| What does a commercial plan pay for a delivery? | **Only from text, and only two of the needed rates** | Case rates in `negotiated_algorithm`; DRG mapping not stated |
| What does Medi-Cal pay for a delivery? | **No** | Rows link to Washington State's methodology |
| What does Medicare Advantage pay? | **No dollar** | "100% of Medicare" |
| What is the list (gross) price? | **Yes, for items** | On payer-less rows |
| What does an uninsured patient pay? | **Only list price** | No cash discount |
| What was actually paid, typically? | **Rarely** | 1,577 medians; 92% of algorithm rows have count 0 |
| Is negotiated ever above gross? | **Not checked** | Gross and rates are on different rows |

## 7. Implications for the pipeline

1. Parse delivery case rates from `negotiated_algorithm`, and keep the DRG mapping as a separate, logged assumption.
2. Treat the Medi-Cal rows as "no published rate" and flag the Washington link.
3. Left-pad MS-DRGs to 3 digits and revenue codes to 4 before grouping or joining.
4. Match CPT-shaped codes regardless of code type (`CPT` at ZSFG, `HCPCS` here).
5. Normalize plan-name spacing (`HMO / PPO` vs. `HMO/PPO`) only after checking that rates match.
6. To compare negotiated vs. gross, join payer rows to the payer-less rows on the item first.

## Appendix: key queries (DuckDB, `file_id = 3`)

```sql
-- Medians and the CMS rule on algorithm rows
SELECT count(*) AS total,
       count(*) FILTER (WHERE median_amount IS NOT NULL) AS with_median,
       count(*) FILTER (WHERE coalesce(payer_name,'') <> '') AS payer_rows,
       count(*) FILTER (WHERE coalesce(negotiated_algorithm,'') <> '') AS algorithm_rows,
       count(*) FILTER (WHERE coalesce(negotiated_algorithm,'') <> '' AND count_raw = '0') AS algorithm_count_0
FROM charges WHERE file_id = 3;

-- Washington vs. California Medicaid links
SELECT count(*) FILTER (WHERE negotiated_algorithm ILIKE '%hca.wa.gov%') AS washington,
       count(*) FILTER (WHERE negotiated_algorithm ILIKE '%dhcs.ca.gov%') AS california
FROM charges WHERE file_id = 3;

-- Delivery case rates from the text, one row per payer/plan
SELECT payer_name, plan_name,
       regexp_extract(any_value(negotiated_algorithm), 'C-Section-Case Rate: ([0-9]+)', 1) AS c_section,
       regexp_extract(any_value(negotiated_algorithm), 'Normal Vaginal Delivery-Case Rate: ([0-9]+)', 1) AS vaginal
FROM charges c JOIN codes k USING (file_id, charge_id)
WHERE c.file_id = 3 AND k.code_type = 'MS-DRG'
  AND k.code IN ('783','784','785','786','787','788','805','806','807')
  AND negotiated_algorithm LIKE '%Case Rate%'
GROUP BY ALL ORDER BY 1, 2;

-- MS-DRG codes stored both as 2 and 3 digits
WITH d AS (SELECT DISTINCT code FROM codes WHERE file_id = 3 AND code_type = 'MS-DRG')
SELECT count(*) FROM d a JOIN d b ON lpad(a.code, 3, '0') = b.code AND a.code <> b.code;
```
