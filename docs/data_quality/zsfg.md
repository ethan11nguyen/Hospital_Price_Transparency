# Data Quality Report — Zuckerberg San Francisco General (ZSFG)

> **Status:** Draft (2026-09-29). Numbers were produced from the DuckDB build (`src/build_db.py`)
> and should be re-verified by `src/dq_checks.py` once that script exists.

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

**Diff against earlier copy:** byte-identical (MD5 match) to the copy downloaded 2026-06-03.
The file has not been republished in 6+ months as of 2026-09-21.

## 2. Summary

- Every row carries a negotiated **dollar** rate, so single-code, single-payer lookups are reliable.
- The file publishes **no cash discount**, **no DRG or APC bundles**, and a `max` column that
  contains the gross charge instead of a negotiated maximum.
- Medians exist on exactly half the rows, and are missing exactly where no claims were recorded.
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
- `contract_internal` is blank on 76 rows.

### 3.3 Cash discount

**None published.** `discounted_cash` equals `gross_charge` on all 14,320 rows (0 rows below gross).
An uninsured patient reading this file sees no discount from list price.

### 3.4 Share of rows with a median

7,159 of 14,320 rows (**50.0%**) have `median_amount`, `10th_percentile`, and `90th_percentile`.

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

All other headers match. The loader normalizes headers on read (strip whitespace around `|`, lowercase).

### 4.2 `min` / `max` columns are not usable

- `standard_charge|max` equals `gross_charge` on **14,304 of 14,320** rows. It is not a de-identified maximum negotiated charge.
- `standard_charge|min` is greater than `max` on **1,035** rows.
- The negotiated rate falls outside the published min–max range on 1,832 rows (651 below min, 1,181 above max).

Do not use either column for price ranges. Compute ranges from `negotiated_dollar` across payers instead.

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
  They may be CPT codes mislabeled as LOCAL — needs spot-checking before reclassifying.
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
| `methodology` | fee schedule 14,264 · other 38 · per diem 18 |

### 4.8 Setting and billing class

| Setting | Billing class | Rows |
|---|---|---:|
| outpatient | facility | 10,460 |
| inpatient | facility | 3,846 |
| inpatient | professional | 12 |
| both | facility | 2 (observation per hour) |

Professional fees are almost entirely absent, so this file cannot show a patient's total cost for any service.

### 4.9 Text encoding

23 rows have non-ASCII characters in `description`, which create near-duplicate labels
(e.g. "HC POCTá Trichomonas…" alongside "HC POCT  Trichomonas…").

### 4.10 Duplicates

No fully identical rows once every column and every code is compared.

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
- **Open question for Stephen:** the brief names "HC Non C-Section Procedures" as the only maternity-shaped charge. Confirm whether the lines above were excluded on purpose (component and time-based charges rather than a delivery bundle).

## 6. What this file can and can't answer

| Question | Answer? | Why |
|---|---|---|
| What does payer X pay for code Y at ZSFG? | **Yes** | Dollar rate on 100% of rows |
| How do the 7 payers compare on the same code? | **Yes** | Most codes are priced by several payers |
| What is the list (gross) price? | **Yes** | 100% populated |
| What does an uninsured patient pay? | **Only list price** | No cash discount published |
| What was actually paid, typically? | **Half the rows** | Median only where claims exist |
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
```
