# Data Quality Report — Zuckerberg San Francisco General (ZSFG)

> **Status:** Updated 2026-10-25. Checked against the CMS v3.0 CSV data dictionary.
> Re-verified 2026-12-05: `src/dq_checks.py zsfg` reproduced all 88 numbers checked from this report.


## 1. File identity

| Field | Value |
|---|---|
| Hospital | Priscilla Chan & Mark Zuckerberg San Francisco General Hospital & Trauma Center |
| Source | ZSFG Billing Assistance page → machine-readable file (Box link) |
| Downloaded | 2026-09-21 (`data/raw/zsfg_mrf_downloaded_2026-09-21.csv`) |
| `last_updated_on` | 3/19/2026 |
| Template version | 3.0.0 (self-reported), CSV **tall** format |
| Size | 14,320 charge rows × 30 columns |
| MD5 | `54041838e2e841403ac45ab811c397da` |
| Date format | M/D/YYYY. CMS requires ISO (YYYY-MM-DD) but explicitly accepts M/D/YYYY. Predates the 2026-04-01 enforcement date. |
| Template current? | Yes, v3.0.0 is current as of 2026-10-25 |

**Diff against earlier copy:** byte-identical (MD5 match) to the copy downloaded 2026-06-03.
The file was unchanged between the two downloads (2026-06-03 and 2026-09-21, 110 days apart); its own `last_updated_on` is 2026-03-19.

## 2. Summary

- Every row carries a negotiated **dollar** rate, so single-code, single-payer lookups are reliable.
- The file publishes **no cash discount**, **no DRG or APC bundles**, and a `max` column that
  contains the gross charge instead of a negotiated maximum.
- Medians exist on half the rows. CMS requires them only for percentage or algorithm rates, and all 83 such rows have one.
- Several coding inconsistencies (revenue-code zero-padding, overloaded `LOCAL` code type,
  a CDM code reused across 40 items) must be handled before any cross-hospital comparison.

## 3. Required checks

### 3.1 Code types present

| Code type | Rows | Distinct codes | Slot |
|---|---:|---:|---|
| RC (revenue code) | 14,239 | 161 | 3 |
| CPT | 14,074 | 2,010 | 2 |
| CDM (chargemaster) | 14,027 | 3,186 | 1 |
| LOCAL | 462 | 185 | 1 and 2 |
| HCPCS | 19 | 5 | 2 |
| MS-DRG / APR-DRG / APC | **0** | 0 | — |

- `code|4`, `modifiers`, `drug_unit_of_measurement`, `drug_type_of_measurement`: empty on every row.
- 227 rows (131 descriptions) have no CPT or HCPCS code at all.

### 3.2 Payers present

| Payer | Plan | Rows | Type |
|---|---|---:|---|
| Anthem Blue Cross Medi-Cal FFS [5001] | Blue Cross Medi-Cal | 5,746 | Medi-Cal |
| Anthem Blue Cross Medi-Cal Delegated [5002] | Blue Cross Medi-Cal | 3,634 | Medi-Cal |
| San Francisco Health Plan [4000] | SFDPH SF Health Plan Non-CHN … Medi-Cal | 2,737 | Medi-Cal |
| Partnership Health Plan [5016] | SFDPH Partnership Health Plan Managed Care | 904 | Medi-Cal |
| Canopy Health Commercial HMO [1012] | SFDPH Canopy Contract | 828 | **Commercial** |
| San Francisco Health Plan – Non-CHN [5031] | SFDPH SF Health Plan Non-CHN … Medi-Cal | 459 | Medi-Cal |
| NMSS San Francisco Health Network [5050] | NMSS SFHN Acute MCALMC [505001] | 12 | Unclassified |

- Canopy Health is the only commercial payer.
- NMSS's 12 rows are exactly the file's 12 `professional` billing-class rows. The file doesn't say what kind of payer NMSS is.
- The same `plan_name` ("Blue Cross Medi-Cal") appears under two payers (FFS vs. Delegated) with different rates, so the contract is `payer_name` + `plan_name`, not `plan_name` alone.
- `contract_internal` (a hospital-created column, which CMS permits) is blank on 76 rows.

### 3.3 Cash discount

**None published.** `discounted_cash` equals `gross_charge` on all 14,320 rows (0 rows below gross).
An uninsured patient reading this file sees no discount from list price.

### 3.4 Share of rows with a median

- 7,159 of 14,320 rows (**50.0%**) have `median_amount`, `10th_percentile`, and `90th_percentile`.
- This is compliant: CMS requires median, percentiles and count only when the negotiated rate is a percentage or algorithm. All 83 percentage rows have a count and a median. For dollar-rate rows, blank is allowed.

### 3.5 Count bands

| Band | Raw values | Rows | Share |
|---|---|---:|---:|
| none | `0` (2,392) or blank (4,769) | 7,161 | 50.0% |
| few | `1 through 10` | 5,369 | 37.5% |
| many | 11 or more | 1,790 | 12.5% |

- Every row with a missing median has `count_band = none`, and every `none` row has a missing median (7,161 = 7,161).
  Missing medians are fully explained by zero or blank claim counts; they are not random gaps.
- `0` and blank are documented differently: all 2,392 `0` rows carry the note
  *"no cpt line level payor reimbursement in the prior 12 months from the last updated date."*
  The 4,769 blank rows carry no explanation.

## 4. Additional findings

### 4.1 Header formatting (vs. CMS `V3.0.0_Tall_CSV_Format_Template.csv`)

| ZSFG header | Template header |
|---|---|
| `standard_charge\| gross` | `standard_charge\|gross` |
| `standard_charge\| discounted_cash` | `standard_charge\|discounted_cash` |
| `standard_charge\| min` | `standard_charge\|min` |
| `standard_charge\| max` | `standard_charge\|max` |
| `Count` | `count` |

These differ from the template's formatting but are **not deficiencies**: the CMS data dictionary states that spaces around pipes and capitalization differences do not generate a deficiency.

Two columns are not in the template:
- `billing_class`: an optional element CMS defines (professional / facility / both).
- `contract_internal`: hospital-created; CMS permits additional hospital data elements.

All template columns are present. Column order differs from the template; the loader reads columns by name. Headers are normalized on read for consistency across hospitals.

### 4.2 `min` / `max` don't follow the CMS definition

CMS defines min/max per item: the lowest and highest negotiated dollar amount **across all payers** for that item. ZSFG fills them per row instead:

- `max` = the row's own gross charge on 14,304 rows. The other 16 are per diem room rows, where `max` = the row's own negotiated rate.
- `min` = the row's own negotiated rate on 13,523 rows, and its gross charge on 797 (mostly Canopy Health).
- The published `max` equals the true highest rate across payers on only **16 of 14,320** rows.

Example, Tdap vaccine (CPT 90715, outpatient):

| Payer | Negotiated | Published min | Published max |
|---|---:|---:|---:|
| Anthem Delegated | $233.66 | $233.66 | $336.00 |
| Anthem FFS | $63.50 | $63.50 | $336.00 |
| SF Health Plan | $63.50 | $63.50 | $336.00 |
| SF Health Plan Non-CHN | $63.50 | $63.50 | $336.00 |

Per CMS, every row should show min $63.50 and max $233.66. Do not use either column; compute ranges from `negotiated_dollar` across payers.

### 4.3 Negotiated rate above gross charge

**1,183 rows** have a negotiated rate higher than the gross charge
(example: HC Repair Complex >7.6 cm, Anthem Delegated, $6,707.20 negotiated vs. $273.00 gross).
Gross charge is not a ceiling in this file.

### 4.4 Revenue codes inconsistently zero-padded

- 90 revenue codes are stored as 3 digits (10,608 rows) and 71 as 4 digits (3,631 rows).
- 71 codes appear **both ways** (e.g. `260` and `0260`).
- Any grouping or join on revenue code will split these items in two. Revenue codes should be left-padded to 4 digits before use.

### 4.5 `LOCAL` code type is used for two different things

- **Slot 1:** 288 rows (93 codes) labeled `LOCAL` have the 5-digit shape of CPT codes (e.g. `57160`, pessary fitting).
  Checked 2026-12-06: all 293 slot-1 `LOCAL` rows (these 288 plus 5 others) carry the same code in slot 2 typed `CPT`, so this is the CPT code repeated in the CDM slot, not a mislabel.
- **Slot 2:** all 169 `LOCAL` codes are a copy of the same row's CDM code, adding no information.

### 4.6 One CDM code reused across 40 items

CDM `250839000020` is attached to 40 different vaccine descriptions (58 rows, all Canopy Health),
each with its own price. In this file, CDM alone does not uniquely identify an item.

### 4.7 Other rate fields

| Field | Finding |
|---|---|
| `negotiated_dollar` | Populated on 14,320 rows (100%) |
| `negotiated_percentage` | 83 rows, all SF Health Plan, all exactly `100.0`, all also have a dollar rate. Meaning unclear. |
| `negotiated_algorithm` | Never used |
| `methodology` | fee schedule 14,264 · other 38 · per diem 18. All values valid. CMS requires an `other` row to explain the contract in its notes (conditional requirement 4); all 38 carry only the count-0 note ("no cpt line level payor reimbursement…"), which explains the missing claims, not the contract. |

### 4.8 Setting and billing class

| Setting | Billing class | Rows |
|---|---|---:|
| outpatient | facility | 10,460 |
| inpatient | facility | 3,846 |
| inpatient | professional | 12 |
| both | facility | 2 (observation per hour) |

- `both` is a valid setting value. `billing_class` is optional in v3.0.
- Professional fees are almost entirely absent, so this file cannot show a patient's total cost for any service.

### 4.9 Text encoding

23 rows have non-ASCII characters in `description`, which create near-duplicate labels
(e.g. "HC POCTá Trichomonas…" alongside "HC POCT  Trichomonas…").

### 4.10 Duplicates

No fully identical rows once every column and every code is compared.

### 4.11 CMS rules this file passes

- No zero or negative values in any numeric column (CMS treats these as deficiencies).
- All 2,392 `count = 0` rows include an explanation in the notes (requirement 9).
- Every row with a negotiated dollar rate has `min` and `max` populated (requirement 6), though with the wrong values (4.2).
- All 83 percentage rows include count and median (requirements 7–8).
- All code types, settings and methodologies are valid values.

## 5. Maternity-related lines (first use case)

There are no DRG case rates, so a delivery cannot be priced as a bundle. The file does contain component lines:

| Description | Setting | Methodology | Gross | Negotiated (payer) |
|---|---|---|---:|---|
| HC Labor and Delivery Semi-Private | inpatient | **per diem** | $9,769 | $4,502.77 (SF Health Plan) |
| HC C-Section 1sr Hour | outpatient | fee schedule | $6,182 | $146.17 (Anthem FFS, Delegated) |
| HC C-Section 1sr Addl 30 Min / 2nd Addl 30 Min | outpatient | fee schedule | $3,149 | $58.47 (Anthem FFS, Delegated) |
| HC Instrument Asstd Delivery Supp | outpatient | fee schedule | $3,713 | $780.72 (Anthem Delegated) · $2.22 (Anthem FFS, SF Health Plan) |
| HC Non C-Section Procedures | outpatient | fee schedule | $3,184 | $146.17 (Anthem FFS, Delegated) |
| HC Labor Delivery per Hour | outpatient | fee schedule | $411 | $58.47 (Anthem FFS, Delegated) |

- All of these use `LOCAL`/CDM codes only, so none are directly comparable to another hospital.
- None have recorded claims (`count` 0 or blank), so no medians.
- C-section and labor charges are coded **outpatient**, which is unexpected for inpatient procedures.
- The per diem room rate is a candidate for fallback tier 2 (per diem × expected length of stay), for SF Health Plan only.
- **Open question for the reviewer:** the brief names "HC Non C-Section Procedures" as the only maternity-shaped charge. Confirm whether the lines above were excluded on purpose (component and time-based charges rather than a delivery bundle).

## 6. What this file can and can't answer

| Question | Answer? | Why |
|---|---|---|
| What does payer X pay for code Y at ZSFG? | **Yes** | Dollar rate on 100% of rows |
| How do the 7 payers compare on the same code? | **Yes** | Most codes are priced by several payers |
| What is the list (gross) price? | **Yes** | 100% populated |
| What does an uninsured patient pay? | **Only list price** | No cash discount published |
| What was actually paid, typically? | **Half the rows** | Median only where claims exist; CMS requires it only for percentage/algorithm rates |
| What is the range of negotiated rates? | **Compute it** | Published min/max columns are unreliable |
| What does a whole delivery (or any episode) cost? | **No** | No DRG/APC bundles, no linkage between component lines |
| What is the total cost to a patient? | **No** | Professional fees nearly absent |
| How does ZSFG compare to other hospitals? | **Partly** | CPT/HCPCS items yes; LOCAL-coded items no |

## 7. Implications for the pipeline

1. Use `negotiated_dollar` as the primary price; show the median beside it only where it exists.
2. Ignore `standard_charge|min` and `|max`; compute ranges from payer rates.
3. Left-pad revenue codes to 4 digits before grouping or joining.
4. Identify items by code type + code, not CDM alone.
5. For the delivery comparison, ZSFG falls to the per diem tier (SF Health Plan) or to "does not publish a negotiated rate for your plan."
6. Normalize valid values on load (CMS treats them as case-insensitive): code types uppercase, methodology and setting lowercase.
7. Tier 1 needs code type MS-DRG or APR-DRG + methodology "case rate" + inpatient. ZSFG has none.

## Appendix: key queries (DuckDB)

```sql
-- Cash discount
SELECT count(*) FILTER (WHERE discounted_cash < gross_charge) AS below_gross,
       count(*) FILTER (WHERE discounted_cash = gross_charge) AS equal_gross
FROM charges;

-- Median coverage vs. count band
SELECT count_band, count(*) AS n_rows,
       count(*) FILTER (WHERE median_amount IS NULL) AS missing_median
FROM charges GROUP BY count_band;

-- max vs. gross, min vs. max
SELECT count(*) FILTER (WHERE max_negotiated = gross_charge) AS max_eq_gross,
       count(*) FILTER (WHERE min_negotiated > max_negotiated) AS min_gt_max
FROM charges;

-- Revenue codes stored both with and without a leading zero
WITH rc AS (SELECT DISTINCT code FROM codes WHERE code_type = 'RC')
SELECT count(*) AS collisions
FROM rc a JOIN rc b ON lpad(a.code, 4, '0') = b.code AND a.code <> b.code;

-- LOCAL codes shaped like CPT
SELECT slot, regexp_matches(code, '^[0-9]{5}$') AS looks_like_cpt, count(*) AS n_rows
FROM codes WHERE code_type = 'LOCAL' GROUP BY 1, 2;

-- Published max vs. the true max across payers for the same item
WITH k AS (SELECT file_id, charge_id,
                  string_agg(code_type || ':' || code, ',' ORDER BY slot) AS codes
           FROM codes GROUP BY 1, 2),
x AS (SELECT c.*,
             max(negotiated_dollar) OVER (
               PARTITION BY k.codes, description, setting, billing_class, modifiers) AS true_max
      FROM charges c JOIN k USING (file_id, charge_id))
SELECT count(*) FILTER (WHERE abs(max_negotiated - true_max) < 0.005) AS max_correct,
       count(*) AS n_rows
FROM x;
```
