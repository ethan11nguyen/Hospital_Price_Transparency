# Data Quality Report — Alta Bates Summit Medical Center, Alta Bates Campus (Sutter Health)

> **Status:** Updated 2026-12-05. Numbers produced by `src/dq_checks.py altabates` (26 checks) from the 2026-10-26 file,
> plus read-only queries for the file-specific findings (key ones in the appendix). Checked against the CMS v3.0 CSV data dictionary.

## 1. File identity

| Field | Value |
|---|---|
| Hospital | Alta Bates Summit Medical Center - Alta Bates Camp (as written, 50 characters; see §4.1) |
| Source | Sutter Health `cms-hpt.txt` (https://www.sutterhealth.org/cms-hpt.txt) → `mrf-url` for this location |
| Downloaded | 2026-10-26 (`data/raw/altabates_mrf_downloaded_2026-10-26.csv`) |
| `last_updated_on` | 2026-04-01 (208 days old when downloaded) |
| Template version | 3.0.0 (self-reported), CSV **tall** format |
| Size | 55,476 charge rows × 29 columns |
| MD5 | `fd579c5544bdf65d0d564e1f0745b251` |
| Date format | YYYY-MM-DD, as CMS asks |
| Other | File starts with a UTF-8 byte-order mark |

**Diff against earlier copy:** byte-identical (same MD5) to the copy downloaded 2026-11-13. The file was not
republished between 2026-10-26 and 2026-11-13 (18 days), and is still dated April 2026.

## 2. Summary

- The hospital name looks cut off at 50 characters ("…Alta Bates Camp").
- Same structure as CPMC Van Ness (same health system): commercial delivery prices published **only as text** in
  `negotiated_algorithm`, no cash discount, gross prices on separate payer-less rows.
- Unlike CPMC, the Medi-Cal rows link to California's Medicaid site, and the 8 Medicare Advantage plans have
  **dollar** delivery rates.
- Mechanically passes CMS's median/count rules, but 19,628 of 20,740 percentage/algorithm rows (95%) report a
  count of 0.
- 38 payer/plan spellings, but only 22 carry rates; the other 16 are modifier-only spellings.

## 3. Required checks

### 3.1 Code types present

| Code type | Rows | Distinct codes |
|---|---:|---:|
| MS-DRG | 27,089 | 889 |
| HCPCS | 23,265 | 9,750 |
| CDM (chargemaster) | 10,846 | 3,259 |
| RC (revenue code) | 10,602 | 124 |
| NDC | 4,374 | 3,263 |
| APC | 2,071 | 109 |
| CPT / APR-DRG / LOCAL | **0** | 0 |

- 440 rows have no code at all; all are modifier rows (a payer and a modifier, no rate), which CMS allows.
- 889 distinct MS-DRG codes (CPMC 786 in 3-digit form, Kaiser 770). *Not checked against the official MS-DRG list;
  some may not be current MS-DRGs.*
- CPT codes are typed `HCPCS` (§4.4).

### 3.2 Payers present

- 38 payer/plan spellings, plus 10,846 rows with no payer (the gross and cash prices sit on their own rows; the
  44,630 payer rows carry no gross charge).
- **Only 22 of the 38 carry rates.** The other 16 are spellings such as `HMO/PPO` or `Medicare Adv_ HMO / PPO`
  (upper case) that appear only on modifier rows, 20 rows each, with no rate. The rate-carrying spellings are mixed
  case (`Hmo/Ppo`, `Medicare Adv_ Hmo / Ppo`). All 22 rate-carrying pairs have delivery-DRG rows.
  *(This changes the reading of the `ASSUMPTIONS.md` entry "17 of its 39 payer/plan pairs have no DRG 807 row":
  the pairs without an 807 row are exactly the 16 modifier-only spellings, not contracts without a delivery price.)*
- United appears as both `Hmo / Ppo` and `Hmo/Ppo` with rates (2,511 rows each) and the same delivery text: the one
  real two-contract question (already in `ASSUMPTIONS.md`).
- Alignment Health Plan (Medicare Advantage) has 10,055 rows, against 1,768 for each of six other Medicare
  Advantage plans. Not investigated.

### 3.3 Cash discount

**None published.** `discounted_cash` equals `gross_charge` on all 10,846 rows that have either (0 rows below gross).

### 3.4 Share of rows with a median

- 1,112 of 55,476 rows (**2.0%**) have `median_amount`, `10th_percentile` and `90th_percentile`. Measured against
  the 44,630 rows that name a payer, it is 2.5%.
- CMS requires a count where the rate is a percentage or algorithm, and a median and percentiles when that count is
  above 0. The file has 20,740 such rows (19,851 algorithm + 889 percentage). All have a count (0 fail), and all
  1,112 with a count above 0 have a median and both percentiles (0 fail).
- **But 19,628 of the 20,740 (95%) report a count of `0`.** The file passes the rule because almost none of these
  rows have claims behind them.

### 3.5 Count bands

| Band | Raw values | Rows | Share |
|---|---|---:|---:|
| none | `0` (19,628) or blank (34,736) | 54,364 | 98.0% |
| few | `1 through 10` | 925 | 1.7% |
| many | 11 or more | 187 | 0.3% |

- All 19,628 `0` rows carry "No services performed during 15-month lookback period." (CMS requirement 9 asks for
  an explanation when the count is 0; this explains the missing median, not the contract.)

## 4. Additional findings

### 4.1 Hospital name cut off at 50 characters

- `hospital_name` and `location_name` both read `Alta Bates Summit Medical Center - Alta Bates Camp`, exactly
  50 characters. It is the first 50 characters of "…Alta Bates Campus" (52 characters).
- CPMC Van Ness's name, from the same system, is also exactly 50 characters, written "Center- Van Ness Campus" with
  no space before the hyphen; with the space it would be 51.
- *(Inference: Sutter's source system limits the name to 50 characters. The file doesn't say.)* CMS asks for the
  hospital's legal business name and sets no length limit. For the product: don't display `hospital_name` from this
  file without a lookup.

### 4.2 Medi-Cal rows link to California's Medicaid site

2,105 rows across 4 Medi-Cal payers say the payer "leverages state specific Medicaid payment methodology" and link
to `https://www.dhcs.ca.gov/provgovpart/`. 0 link to Washington's `hca.wa.gov`. This is the contrast with CPMC, whose
same sentence points to Washington State.

### 4.3 `min` / `max` follow the CMS definition

On all 23,450 rows with a dollar rate, published min and max equal the true lowest and highest negotiated dollar
amount across payers for that item.

### 4.4 Code formatting

- **Revenue codes:** all 124 written with 3 digits (10,602 rows); none stored both ways. Left-pad to 4 digits for
  cross-hospital joins.
- **MS-DRG codes:** all 889 have 3 digits (unlike CPMC).
- **CPT codes typed HCPCS:** 6,517 five-digit numeric codes (14,259 code rows) are typed `HCPCS`. Valid (CPT is HCPCS
  Level I), but match on the code, not code type + code.

### 4.5 Case rates written as text

8,001 rows (9 payer/plans) carry `Case Rate: <number>` inside `negotiated_algorithm`, with a blank dollar field on all
8,001. The row-1 attestation (answered `true`) says all charges that "can be expressed as a dollar amount" are in
dollars. Whether a case rate subject to "lesser than charges" and a stop-loss threshold qualifies is CMS's call; the
report states the fact.

### 4.6 Methodology, setting and billing class

| Methodology | Rows |
|---|---:|
| fee schedule | 23,450 (all dollar) |
| other | 19,851 (all algorithm text) |
| percent of total billed charges | 889 (all Health Plan Of San Mateo Medi-Cal, all 28%) |
| blank | 11,286 (10,846 payer-less rows + 440 modifier rows) |

- Setting: inpatient 33,866 · outpatient 21,170 · both 440. Billing class: all `facility`.
- The 19,851 algorithm rows reuse 26 distinct contract texts.
- 7,648 item/payer groups have exactly two rows (one dollar, one text); 1 group has three. Example: each Medicare
  Advantage plan's MS-DRG 807 has a `fee schedule` dollar row and an `other` row reading "MSDRG Base Rate: 100% of
  Medicare."

### 4.7 Text, duplicates and CMS rules

- No non-ASCII descriptions. 1,109 rows have a curly apostrophe in the notes ("payer’s algorithm"); CPMC uses a
  straight one. Cosmetic.
- No identical rows.
- 0 rows fail CMS conditional requirements 1, 3, 4, 5, 6, 9, 10 or 12; no zero or negative values; no invalid counts.

### 4.8 The third rate's number appears elsewhere in the file

Blue Shield Hmo/Ppo's `fee schedule` dollar rate for MS-DRG 493 (an orthopedic DRG) is **$59,798**, the same number as
Blue Shield's third delivery rate in its TiC files. Meaning not established; it belongs with the open question on the
third rate's source.

## 5. Maternity-related lines (first use case)

The nine delivery MS-DRGs (783–788, 805–807) have 261 payer rows; 72 carry a dollar rate (all Medicare Advantage).

**Commercial and individual plans: case rates in text**, identical on all nine DRG rows for each payer:

| Payer | Plan | C-section case rate | Vaginal case rate |
|---|---|---:|---:|
| Aetna | Hmo/Ppo | 36,808 | 23,969 |
| Blue Shield | Hmo/Ppo | 36,581 | 23,436 |
| Blue Shield | Individual | 28,167 | 18,048 |
| Cigna | Hmo/Ppo | 35,803 | 23,387 |
| Health Net | Hmo/Ppo | 29,804 | 19,386 |
| United | Hmo / Ppo and Hmo/Ppo | 29,174 | 18,918 |

- As at CPMC, the text doesn't say which DRGs each rate covers; Blue Shield's TiC files show a third rate.
- Anthem Hmo/Ppo and Anthem Individual list per diems but no delivery case rate.

**Medi-Cal:**

| Payer | What the file publishes for delivery |
|---|---|
| Alameda Alliance | C-section case rate 10,374 for 4 days; vaginal case rate 10,374 for 3 days; additional days 3,869 |
| Contra Costa Health Plan | Delivery per diem 3,453 (C-section and vaginal) |
| Health Plan Of San Mateo | 28% of total billed charges |
| Anthem, Health Net | Link to California's Medicaid methodology (§4.2), no number |

**Medicare Advantage (8 plans):** the same `fee schedule` dollar rate for every plan, e.g. MS-DRG 807 $8,459.78 and
MS-DRG 788 $11,644.65, beside a text row reading "MSDRG Base Rate: 100% of Medicare."

**Medians on delivery rows:** 50 of 261 have one. Health Net Hmo/Ppo's median for MS-DRG 787 (C-section with CC) is
**$1,271.94** (10th = 90th, count "1 through 10") against a C-section case rate of $29,804. The file doesn't explain it.

## 6. What this file can and can't answer

| Question | Answer? | Why |
|---|---|---|
| What does payer X pay for an item with a dollar rate? | **Yes** | 23,450 fee-schedule rows |
| What does a commercial plan pay for a delivery? | **Only from text, and only two of the needed rates** | Case rates in `negotiated_algorithm`; DRG mapping not stated |
| What does Medi-Cal pay for a delivery? | **For 2 plans, with assumptions** | Alameda Alliance case rate + days; Contra Costa per diem × stay |
| What does Medicare Advantage pay for a delivery? | **Yes** | Dollar rate per DRG, same for all 8 plans |
| What is the list (gross) price? | **Yes, for items** | On payer-less rows |
| What does an uninsured patient pay? | **Only list price** | No cash discount |
| What was actually paid, typically? | **Rarely** | 1,112 medians; 95% of percentage/algorithm rows have count 0 |
| What is this hospital's name? | **Not from this file alone** | Cut off at 50 characters |

## 7. Implications for the pipeline

1. Parse delivery case rates from `negotiated_algorithm`; keep the DRG mapping as a logged assumption.
2. Count payer/plan pairs only where a rate exists; modifier-only spellings are not contracts.
3. Take the hospital's display name from `cms-hpt.txt` or a lookup, not from `hospital_name`.
4. For Medicare Advantage, prefer the `fee schedule` dollar row over the "100% of Medicare" text row.
5. Left-pad revenue codes to 4 digits; match CPT-shaped codes regardless of code type.

## Appendix: key queries (DuckDB, `file_id = 4`)

```sql
-- Medians and the CMS rule on percentage/algorithm rows
SELECT count(*) AS total,
       count(*) FILTER (WHERE median_amount IS NOT NULL) AS with_median,
       count(*) FILTER (WHERE coalesce(negotiated_algorithm,'') <> '' OR negotiated_percentage IS NOT NULL) AS needs_count,
       count(*) FILTER (WHERE (coalesce(negotiated_algorithm,'') <> '' OR negotiated_percentage IS NOT NULL)
                          AND count_raw = '0') AS needs_count_and_count_0
FROM charges WHERE file_id = 4;

-- Payer/plan spellings: with rates vs. modifier-only
SELECT count(*) AS spellings,
       count(*) FILTER (WHERE rated > 0) AS with_rates,
       count(*) FILTER (WHERE rated = 0) AS modifier_only
FROM (SELECT payer_name, plan_name,
             count(*) FILTER (WHERE negotiated_dollar IS NOT NULL OR negotiated_percentage IS NOT NULL
                                OR coalesce(negotiated_algorithm,'') <> '') AS rated
      FROM charges WHERE file_id = 4 AND coalesce(payer_name,'') <> '' GROUP BY ALL);

-- Hospital name length
SELECT hospital_name, length(hospital_name) FROM files WHERE file_id IN (3, 4);
```
