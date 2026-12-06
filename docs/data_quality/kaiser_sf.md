# Data Quality Report — Kaiser Foundation Hospital, San Francisco (Kaiser SF)

> **Status:** Updated 2026-12-05. Numbers produced by `src/dq_checks.py kaiser` (26 checks) from the 2026-10-25 file,
> plus read-only queries for the file-specific findings (key ones in the appendix). Checked against the CMS v3.0 CSV data dictionary.
> Terms: an "item × plan row" is one item priced for one plan. The file is in the wide layout, so each
> line of the file becomes three rows here (COMMERCIAL, MEDICARE, MEDICAID).

## 1. File identity

| Field | Value |
|---|---|
| Hospital | Kaiser Foundation Hospital - San Francisco |
| Source | Kaiser Permanente Northern California price transparency page → hospital standard charges CSV |
| Downloaded | 2026-10-25 (`data/raw/kaiser_sf_mrf_downloaded_2026-10-25.csv`) |
| `last_updated_on` | 4/1/2026 (207 days old when downloaded) |
| Template version | 3.0.1 (self-reported), CSV **wide** format |
| Size | 328,536 file rows × 42 columns → 985,608 item × plan rows |
| MD5 | `3c2c37b9a519ee32dfb457ce5e4d545b` |
| Date format | M/D/YYYY. CMS asks for YYYY-MM-DD but accepts M/D/YYYY. |

**Diff against earlier copy:** byte-identical (same MD5) to the copy downloaded 2026-11-15.
The file was not republished between 2026-10-25 and 2026-11-15, and is still dated April 2026.
That window is only 21 days, so this says little about how often Kaiser republishes.

## 2. Summary

- Kaiser publishes **MS-DRG delivery rates in dollars** for all three of its plans, and is the only one of the
  four hospitals with a **cash price below gross** (about 44% below on average).
- The rates are not a simple case rate. Each DRG has three numbers (Day 1, Day 2-3, Day 4+), the
  methodology says `per diem`, and the note calls it a `case rate`. How to turn this into one delivery price is
  an open decision.
- **Commercial DRG rates include professional services**, so they are not like-for-like with Sutter's
  facility-only case rates.
- 40,071 medians sit beside a claim count of `0`, which CMS says not to encode.
- 902,152 of the 985,608 rows (91.5%) carry no rate at all. They are mostly supplies whose note says they are
  paid inside a case rate.
- Plan names are generic (COMMERCIAL / MEDICARE / MEDICAID under one payer), so a patient can't match them to
  a named product.

## 3. Required checks

### 3.1 Code types present

| Code type | Item × plan rows | Distinct codes |
|---|---:|---:|
| HCPCS | 879,003 | 4,059 |
| CDM (chargemaster) | 59,310 | 3,490 |
| RC (revenue code) | 50,022 | 34 |
| CPT | 30,027 | 8,776 |
| NDC | 29,598 | 9,633 |
| MS-DRG | 6,930 | 770 |
| APR-DRG / APC / LOCAL | **0** | 0 |

- The file uses two code slots.
- MS-DRG rows: 770 DRGs × 3 day tiers × 3 plans = 6,930.

### 3.2 Payers present

| Payer | Plan | Rows |
|---|---|---:|
| Kaiser Foundation Health Plan, Inc. | COMMERCIAL | 328,536 |
| Kaiser Foundation Health Plan, Inc. | MEDICARE | 328,536 |
| Kaiser Foundation Health Plan, Inc. | MEDICAID | 328,536 |

- One payer, which is Kaiser's own health plan. There are no outside insurers.
- The plan names are categories, not products. The file doesn't say which Kaiser commercial, Medicare
  Advantage or Medi-Cal products each one covers.

### 3.3 Cash discount

**Published, and below gross on almost every item.** Of 324,874 items with a gross charge,
`discounted_cash` is below gross on 324,266 and equal on 608. Average discount 43.9%, median 44.0%.
Kaiser is the only one of the four hospitals whose cash price is below gross.
The 6,930 MS-DRG rows have no gross charge and no cash price, so there is no cash price for a delivery.

### 3.4 Share of rows with a median

- 40,708 of 985,608 rows (**4.1%**) have `median_amount`, `10th_percentile` and `90th_percentile`. The share
  is low because 902,152 rows carry no rate of any kind. Nearly all of them are `other` rows whose payer note
  says the item is paid inside a case rate.
- CMS requires a count where the negotiated rate is a percentage or algorithm, and a median and percentiles
  when that count is above 0. Kaiser has 42,905 such rows, all "percent of total billed charges," and every
  median in the file is on one of them. 42,903 of the 42,905 have a count. **2 have a blank count, which fails
  the requirement.** These are the "Bilateral procedure" modifier rows for Medicare and Medicaid. The 2,195
  percentage rows with no median all have a count of 0, which is what CMS asks for.
- **Medians beside a count of 0.** 40,071 of the 40,708 medians sit on rows whose count is `0`. CMS says
  not to encode the median and percentiles when the count is 0. Only 637 medians have a count of 1 or more.
  On all 40,071 rows, the median, 10th and 90th percentile are the same number, and on 26,993 of them the
  median equals gross charge × the row's percentage. *(Inference, not stated in the file: these values look
  calculated from the contract rather than taken from claims.)*

### 3.5 Count bands

| Band | Raw values | Rows | Share |
|---|---|---:|---:|
| none | `0` (42,272) or blank (942,699) | 984,971 | 99.9% |
| few | `1 through 10` | 414 | <0.1% |
| many | 11 or more | 223 | <0.1% |

- Blank is the default here: the no-rate supply rows have no count. All 42,272 `0` rows carry a note
  (CMS conditional requirement 9 passes).
- Unlike ZSFG, a missing median does **not** line up with `none`: 40,071 `none` rows have a median (§3.4).

## 4. Additional findings

### 4.1 File format (vs. the CMS v3.0.0 wide template)

| Observation | CMS position |
|---|---|
| File starts with a UTF-8 byte-order mark | Not addressed; the loader strips it |
| Self-reported version 3.0.1 | The CMS repo (github.com/CMSgov/hospital-price-transparency) publishes only `V3.0.0` templates, and we found no 3.0.1. |
| Extra column `modifier`, empty on every row, beside the template's `modifiers` | Hospital-created columns are permitted |
| Row 2 has a tenth value (`kp.org/mfa/ncal`) under a blank header | Observation |
| All 27 payer-specific headers keep the template's square brackets around the payer and plan names | CMS says bracketed placeholders "must be updated"; whether keeping the brackets around a real name is a deficiency is CMS's call |
| `license_number\|CA` holds `220000188 \| CA`; `hospital_address` is wrapped in literal quote characters; `location_name` ends in a space | Observations; CMS says inadvertently inserted spaces don't generate a deficiency |

### 4.2 `min` / `max` follow the CMS definition

Of 13,521 items with a dollar rate, the published min and max equal the true lowest and highest
negotiated dollar amount across plans on **all 13,521**. This passes, unlike ZSFG (§4.2 there).

### 4.3 Negotiated rate above gross charge

**1,957 rows** have a negotiated dollar rate above the gross charge: case rate 1,696 · other 161 ·
fee schedule 100. 12 of them have a gross charge of $0.01 or less, which looks like a placeholder
(example: "INSERTION NON-BIODEGRADABLE RX DELIVERY IMPL 4/>", COMMERCIAL, case rate $1,510 vs. gross $0.01).
As at ZSFG, gross is not a ceiling.

### 4.4 Revenue codes

All 34 revenue codes are written with 3 digits (50,022 rows). They are consistent within the file but need the
same left-padding to 4 digits as ZSFG before any cross-hospital join.

### 4.5 Methodology and rows with no rate

| Methodology | Rows | Of which no rate at all |
|---|---:|---:|
| other | 909,718 | 901,870 |
| percent of total billed charges | 42,905 | 0 |
| case rate | 13,107 | 0 |
| fee schedule | 12,948 | 282 |
| per diem | 6,930 | 0 |

- The 901,870 `other` rows have no dollar, percentage or algorithm. Their note says the item is paid inside a
  case rate (900,708 rows: "Reimbursement for this supply is included in case rate…").
- The 282 `fee schedule` rows with no rate carry a note that lab work is included in the case rate when it is
  part of a covered service.
- So 985,608 is a count of item × plan rows, **not** a count of prices: 83,456 rows carry a rate.
- Percentage rates take 6 distinct values, from 16.7% to 90.0%.

### 4.6 Setting and billing class

| Setting | Rows |
|---|---:|
| both | 978,621 |
| inpatient | 6,987 |
| outpatient | 0 |

- There is no `billing_class` column (optional in v3.0).
- Kaiser items can't be filtered to outpatient by setting.

### 4.7 Text encoding

516 rows (172 distinct descriptions) have non-ASCII characters in `description`.

### 4.8 Duplicates

No identical rows.

### 4.9 CMS rules this file passes

- No zero or negative values in any numeric column, and no invalid count values.
- 0 rows fail conditional requirements 1, 3, 4, 5, 6, 9, 10 or 12.
- Fails: requirement 7 on 2 rows and requirement 8 on 2 rows (the same "Bilateral procedure" rows, §3.4).
- Medians are encoded beside a count of 0 on 40,071 rows (§3.4).

## 5. Maternity-related lines (first use case)

Kaiser publishes MS-DRG rates for every delivery DRG, for all three plans. Each DRG has three rates whose note
reads "Day 1 rate / Day 2-3 rate / Day 4+ rate - Inpatient service based on DRG and length of stay - case rate
is inclusive of all facility services" (COMMERCIAL: "facility and professional services"). Methodology is
`per diem` on all 6,930 MS-DRG rows. No gross or cash price on any.

Day 1 / Day 2-3 / Day 4+ rates, in dollars:

| MS-DRG | What it is | COMMERCIAL | MEDICAID | MEDICARE |
|---|---|---|---|---|
| 807 | Vaginal, no CC/MCC | 16,706 / 8,353 / 6,682 | 3,654 / 1,827 / 1,461 | 3,381 / 1,690 / 1,352 |
| 806 | Vaginal, CC | 17,360 / 8,680 / 6,944 | 3,797 / 1,898 / 1,519 | 3,513 / 1,757 / 1,405 |
| 805 | Vaginal, MCC | 17,237 / 8,619 / 6,895 | 3,770 / 1,885 / 1,508 | 3,488 / 1,744 / 1,395 |
| 788 | C-section, no CC/MCC | 35,051 / 5,258 / 5,258 | 7,666 / 1,150 / 1,150 | 7,093 / 1,064 / 1,064 |
| 787 | C-section, CC | 38,887 / 5,833 / 5,833 | 8,505 / 1,276 / 1,276 | 7,869 / 1,180 / 1,180 |
| 786 | C-section, MCC | 42,315 / 6,347 / 6,347 | 9,255 / 1,388 / 1,388 | 8,563 / 1,284 / 1,284 |
| 785 | C-section w/ sterilization, no CC/MCC | 37,573 / 5,636 / 5,636 | 8,218 / 1,233 / 1,233 | 7,603 / 1,141 / 1,141 |
| 784 | C-section w/ sterilization, CC | 41,669 / 6,250 / 6,250 | 9,114 / 1,367 / 1,367 | 8,432 / 1,265 / 1,265 |
| 783 | C-section w/ sterilization, MCC | 55,316 / 8,297 / 8,297 | 12,099 / 1,815 / 1,815 | 11,194 / 1,679 / 1,679 |
| 798 | Vaginal w/ sterilization/D&C, no CC/MCC | 36,505 / 5,476 / 5,476 | 7,984 / 1,198 / 1,198 | 7,387 / 1,108 / 1,108 |
| 797 | Vaginal w/ sterilization/D&C, CC | 38,236 / 5,735 / 5,735 | 8,363 / 1,254 / 1,254 | 7,738 / 1,161 / 1,161 |
| 796 | Vaginal w/ sterilization/D&C, MCC | 42,164 / 6,325 / 6,325 | 9,222 / 1,383 / 1,383 | 8,532 / 1,280 / 1,280 |
| 768 | Vaginal w/ other O.R. procedure | 27,657 / 4,149 / 4,149 | 6,049 / 908 / 908 | 5,597 / 840 / 840 |

- **How the day tiers combine is not stated in the file.** The file doesn't say whether "Day 2-3 rate" is paid
  per day on days 2 and 3, or is the total for a 2–3 day stay. Two facts from the file favor the per-day reading:
  - Read as a total, a 2-day vaginal stay (MS-DRG 807, COMMERCIAL) would be priced at $8,353, half the 1-day
    price of $16,706. A longer stay would cost less.
  - The later tiers are exact fractions of Day 1: for 807, Day 2-3 is 50% and Day 4+ is 40%; for 788, both
    later tiers are 15%. That is the shape of a per-day schedule, and it matches methodology `per diem`.
  - This report treats the tiers as per-day rates **as an assumption** (`ASSUMPTIONS.md`). No delivery price is
    computed here; that belongs in the prototype, with an explicit length-of-stay rule.
- The note on all DRG rows adds "For DRGs 790-795 - if for well baby visit - reimbursement is $0."
- "MEDICAID" is one generic plan. The file doesn't say which Medi-Cal managed-care plan(s) it covers.

## 6. What this file can and can't answer

| Question | Answer? | Why |
|---|---|---|
| What does Kaiser's plan pay for code Y? | **Yes, by plan category** | Dollar or percentage rate on 83,456 rows; plans are COMMERCIAL / MEDICARE / MEDICAID only |
| What does an outside insurer pay at Kaiser SF? | **No** | Only Kaiser's own plan is listed |
| What is the list (gross) price? | **Yes, for items** | Not for DRGs |
| What does an uninsured patient pay? | **Yes, for items** | Cash price ~44% below gross; none for DRGs |
| What was actually paid, typically? | **Almost never** | 637 medians with a real count |
| What is the range of negotiated rates? | **Yes** | Published min/max are correct |
| What does a whole delivery cost? | **Partly** | DRG rates by day tier; needs a length-of-stay rule |
| Is it comparable to Sutter's delivery rates? | **Not directly** | Commercial includes professional services; day-tiered, not a flat case rate |

## 7. Implications for the pipeline

1. Treat rows with no dollar, percentage or algorithm as "included in a case rate," not as prices.
2. Kaiser DRG rates need a fallback-tier decision (per diem × length of stay vs. case rate) and a rule for how
   the three day tiers combine.
3. Flag Kaiser COMMERCIAL delivery prices as "facility + professional" wherever they appear beside facility-only
   prices.
4. Don't show a median beside a count of 0; treat those 40,071 medians as missing.
5. Left-pad revenue codes to 4 digits, as for ZSFG.
6. Map the generic plan names to products only with a source; otherwise label them "Kaiser commercial / Medicare /
   Medi-Cal (unspecified product)."

## Appendix: key queries (DuckDB, `file_id = 2`)

```sql
-- Share with a median; CMS rule on percentage rows; medians beside count 0
SELECT count(*) AS total,
       count(*) FILTER (WHERE median_amount IS NOT NULL) AS with_median,
       count(*) FILTER (WHERE negotiated_percentage IS NOT NULL OR coalesce(negotiated_algorithm,'') <> '') AS needs_count,
       count(*) FILTER (WHERE median_amount IS NOT NULL AND count_raw NOT IN ('', '0')) AS median_real_count
FROM charges WHERE file_id = 2;

SELECT count(*), count(*) FILTER (WHERE median_amount = p10_amount AND median_amount = p90_amount)
FROM charges WHERE file_id = 2 AND count_raw = '0' AND median_amount IS NOT NULL;

-- Cash discount, one row per item (each item appears once per plan)
SELECT count(*) FILTER (WHERE discounted_cash < gross_charge) AS below_gross,
       count(*) FILTER (WHERE discounted_cash = gross_charge) AS equal_gross,
       avg(1 - discounted_cash / gross_charge) FILTER (WHERE gross_charge > 0) AS avg_discount
FROM charges WHERE file_id = 2 AND plan_name = 'COMMERCIAL';

-- Negotiated above gross, by methodology
SELECT methodology, count(*), count(*) FILTER (WHERE gross_charge <= 0.01) AS placeholder_gross
FROM charges WHERE file_id = 2 AND negotiated_dollar > gross_charge GROUP BY 1;

-- Delivery DRG rates by plan and day tier
SELECT k.code, c.plan_name, c.negotiated_dollar, left(c.additional_payer_notes, 15) AS tier
FROM charges c JOIN codes k USING (file_id, charge_id)
WHERE c.file_id = 2 AND k.code_type = 'MS-DRG' AND k.code IN ('805','806','807','783','784','785','786','787','788')
ORDER BY 1, 2, 3 DESC;
```
