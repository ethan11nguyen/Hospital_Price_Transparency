# Assumptions & Decisions Log

## 2026-09-21 — File freshness check
Verified via MD5 hash (not just the last_updated_on field) that ZSFG's
current MRF is byte-identical to the 6/3/2026 copy. No changes in 6+
months. Treating last_updated_on as reliable for now, but flagging that
it wasn't independently useful here since the file simply hasn't moved.

## 2026-09-29 - Keeping identical files
Will be keeping the June copy and the 9/21 download as separate files
even though they are identical, to keep the origin clear

## 2026-09-29 - Header formatting (vs. CMS V3.0.0 tall template):
5 headers deviate from the template. `standard_charge| gross`, `| discounted_cash`, `| min`, and `| max` have a space after the pipe (the template has none), and `Count` is capitalized (the template uses `count`). All other headers match. Source: documentation/CSV/templates/V3.0.0_Tall_CSV_Format_Template.csv, CMSgov/hospital-price-transparency.

## 2026-09-29 — Environment and stack
Conda env `zsfg` from conda-forge (Python 3.11, pandas 3.0, duckdb). DuckDB instead of
PostgreSQL for now: single-file, no server, anyone can clone and run. SQL is
Postgres-compatible, so moving to Postgres later is cheap if the project needs
a multi-user backend.

## 2026-09-29 — Read every field as text first
Charges are loaded with dtype=str and keep_default_na=False. Nothing is
converted automatically: codes keep leading zeros, and blank cells stay "" so
that blank and "0" remain distinguishable. Conversion happens only in explicit
cleaning steps.

## 2026-09-29 — Normalize column headers on load
ZSFG's headers deviate from the CMS V3.0.0 template (see data-quality report).
All headers are normalized on read: whitespace around "|" stripped, then
lowercased. Every hospital loads into the same column names regardless of its
formatting. Headers are then renamed to SQL-friendly names in the database
(e.g. standard_charge|gross -> gross_charge).

## 2026-09-29 — Numeric conversion fails loudly
Price columns are converted to numbers, but any non-blank value that isn't a
clean number stops the loader with examples, instead of silently becoming
missing (pd.to_numeric errors="coerce" alone would hide bad values).

## 2026-09-29 — Codes stored by type, not slot
Codes are moved into their own table (file_id, charge_id, slot, code,
code_type). Queries filter on code_type, never slot position, because the
template doesn't fix which slot holds which code type.

## 2026-09-29 — Database is rebuilt from raw
data/processed/mrf.duckdb is rebuilt from data/raw/ on every run and never
edited by hand.

## 2026-09-29 — Ignore published min/max
ZSFG's standard_charge|max equals the gross charge on 14,304 of 14,320 rows,
and min exceeds max on 1,035 rows. Negotiated ranges will be computed from
negotiated_dollar across payers instead of using these columns.

## 2026-09-29 — Negotiated dollar is the primary price
negotiated_dollar is populated on 100% of ZSFG rows; median is populated on
only 50%. The negotiated dollar is shown as the primary figure, with the median
beside it only where it exists. The two are never mixed across hospitals.

## 2026-09-29 — Data source
ZSFG MRF downloaded 2026-09-21 from the hospital's Billing Assistance page:
https://sanfranciscogeneralhospitalfou.box.com/shared/static/bj0pj6iqcpc6bmb4yp7kobuz772j0jtl.csv
Raw files are gitignored, so this entry is the record of where they came from.

## 2026-09-29 — Count confidence bands
Raw count is kept as-is; count_band is added: none (0 or blank), few
("1 through 10"), many (11+), invalid (anything else). Blank and "0" are both
"none" even though ZSFG documents them differently (only "0" rows carry a
"no reimbursement in prior 12 months" note).

## 2026-10-25 — Template version is current
v3.0.0 is the current CMS template. Checked: CMSgov/hospital-price-transparency
(CSV folder last changed ~11 months ago, README ~9 months ago), CMS HPT page
(CY2026 requirements enforced from 2026-04-01), CY2027 OPPS proposed rule
(request for information only, no template change). Recheck after the CY2027
OPPS final rule (expected ~Nov 2026).

## 2026-10-25 — Correction: header formatting is allowed (revises 2026-09-29)
The 9/29 entry called ZSFG's headers deviations. The CMS data dictionary says
spaces around pipes and capitalization differences do not generate a
deficiency. ZSFG also has two columns not in the template: billing_class (an
optional element CMS defines) and contract_internal (hospital-created, which
CMS permits). Header normalization stays, for consistency across hospitals.
Columns are read by name, so ZSFG's different column order doesn't matter.

## 2026-10-25 — What ZSFG's min/max contain (refines 2026-09-29)
CMS defines min/max per item, across all payers' negotiated dollar amounts.
ZSFG instead fills them per row: max = the row's own gross charge (14,304
rows; the other 16 are per diem rows where max = the row's negotiated rate);
min = the row's own negotiated rate (13,523 rows) or its gross (797 rows).
Published max matches the true max across payers on only 16 of 14,320 rows.
Decision unchanged: compute ranges from negotiated_dollar.

## 2026-10-25 — Median coverage is not a gap (refines 2026-09-29)
CMS requires median/percentiles/count only when the rate is a percentage or
algorithm. All 83 ZSFG percentage rows have a count and median. Blank medians
on dollar-rate rows are allowed. Negotiated dollar stays the primary figure.

## 2026-10-25 — Delivery comparison tiers
Tier 1 = code type MS-DRG or APR-DRG + methodology "case rate" + setting
inpatient. Tier 2 = methodology "per diem" × expected length of stay.
Tier 3 = itemized revenue-code lines (0722, 012x, 017x), labeled as an
approximation. Tier 4 = gross + cash only. Code type "DRG" (no grouper named)
and any MS-DRG vs. APR-DRG pairing are treated as "cannot compare."

## 2026-10-25 — DRG code check (partial)
FY2027 IPPS final rule lists MS-DRG changes for MDCs 04, 05, 08, 10, 11, 12,
13, 25; not MDC 14 (pregnancy), so 783–788, 805–807, 795 likely unchanged.
Medi-Cal used APR-DRG v42.0 for admissions 7/1/2025–6/30/2026. Not yet
confirmed against the FY2027 definitions manual or the current DHCS version.

## 2026-10-26 — Normalize valid values on load
CMS treats valid values as case-insensitive. Code type columns are stripped
and uppercased (CPT, MS-DRG); setting, methodology and billing_class are
stripped and lowercased (inpatient, case rate). Codes themselves are not
changed. Resolves the open question from 2026-10-25.

## 2026-10-26 — Parse last_updated_on as a date
CMS requires YYYY-MM-DD but accepts M/D/YYYY and MM/DD/YYYY. The loader
accepts exactly those and stops with an error on anything else. The files
table stores the parsed date (last_updated_on) and the original text
(last_updated_on_raw). Resolves the open question from 2026-10-25.

## 2026-10-26 — Raw file naming convention
Downloaded MRFs are renamed to <hospital>_mrf_downloaded_<YYYY-MM-DD>.csv
(the date is the download date, not last_updated_on). This keeps data/raw/
readable as more hospitals are added and prevents re-downloads from
overwriting older copies. The original filename, source page, and MD5 of
each file are recorded in its data-source entry, since renaming discards
the original name.

## 2026-10-26 — Data source: Kaiser San Francisco Medical Center
Downloaded 2026-10-25 from Kaiser Permanente's Northern California price
transparency page:
https://healthy.kaiserpermanente.org/northern-california/doctors-locations/price-transparency
Original filename: 941105628-san-francisco-medical-center-standard-charges-ncal-en.csv
(941105628 = Kaiser Foundation Hospitals' tax ID)
Renamed to: kaiser_sf_mrf_downloaded_2026-10-25.csv
MD5: 3c2c37b9a519ee32dfb457ce5e4d545b 
File self-reports version 3.0.1, last_updated_on 4/1/2026, wide format.
This is the hospital standard-charges file (45 CFR 180), not Kaiser's health
plan Transparency in Coverage files (in-network rates / allowed amounts),
which use a different format and were not downloaded.

## 2026-10-26 — Wide format support
The loader detects layout from the header row: "tall" if a payer_name column
exists, "wide" if any payer-specific column exists (standard_charge|payer|plan|field
or field|payer|plan), otherwise it stops with an error. Wide files are reshaped
to tall (one row per item x payer/plan) before cleaning, so all later steps are
shared. Tested on Kaiser SF: 328,536 wide rows -> 985,608 tall rows (3 plans).

## 2026-10-26 — Wide reshape rules
- Payer and plan names keep their original capitalization (they are values, not
  headers, so header normalization doesn't touch them).
- Surrounding square brackets are stripped from payer/plan names: Kaiser left the
  template's placeholder brackets in ("[KAISER FOUNDATION HEALTH PLAN, INC.]").
- A payer/plan block missing any of the 9 payer-specific columns stops the
  loader (CMS requires all 9 for each payer/plan).
- A header with too many "|" pieces stops the loader rather than guessing
  which piece is the payer or plan.
- For each item, a payer/plan with no values in any of its 9 fields is dropped,
  so files with many plans don't produce empty rows. (Kaiser: none dropped,
  because methodology is filled on every row.)
- additional_payer_notes (wide only) is kept as its own column; Kaiser uses it
  for its Day 1 / Day 2-3 / Day 4+ DRG rates.

## 2026-10-26 — NULL vs. blank across hospitals
Within a file, blank cells stay "". Columns that only some hospitals publish
(billing_class, contract_internal from ZSFG; modifier, additional_payer_notes
from Kaiser) are NULL for hospitals whose file lacks them. NULL means "no such
column in this file"; "" means "column exists, cell empty."

## 2026-10-26 — Data source: CPMC Van Ness Campus (Sutter)
Downloaded 2026-10-26 from Sutter Health's cost transparency page
(https://www.sutterhealth.org/billing-insurance/costs-and-charges/cost-transparency),
"CPMC – Van Ness Campus and Pacific Heights Outpatient Center" > Chargemaster (CSV).
Original filename: 940562680-1740348929_california-pacific-medical-center-van-ness-campus_standardcharges.csv
Renamed to: cpmc_vanness_mrf_downloaded_2026-10-26.csv
MD5: 62697768ae13b7d8c9f45e76f8190654
Chosen over CPMC Davies and Mission Bernal because Van Ness is where CPMC's
deliveries happen (Mission Bernal's obstetrics moved there).

## 2026-10-26 — Data source: Alta Bates Summit, Alta Bates Campus (Sutter)
Downloaded 2026-10-26 from the same Sutter page, "Alta Bates Summit Medical
Center - Alta Bates Campus" > Chargemaster (CSV).
Original filename: 940562680-1639523004_alta-bates-summit-medical-center-alta-bates-campus_standardcharges.csv
Renamed to: altabates_mrf_downloaded_2026-10-26.csv
MD5: fd579c5544bdf65d0d564e1f0745b251
Chosen over the Summit, Hawthorne and Herrick campuses because the Alta Bates
campus houses the birth center.

## 2026-10-26 — Sutter delivery case rates: mapping text labels to DRGs

**What I found:** In both Sutter files (CPMC Van Ness, Alta Bates), the delivery MS-DRG rows have methodology `other` and no dollar amount. The case rates are in the `negotiated_algorithm` text, e.g. `[C-Section-Case Rate: 29174] [Normal Vaginal Delivery-Case Rate: 18918]`. The same full contract text is repeated on every DRG row. The C-section rate appears on the DRG 807 row (vaginal delivery), so the file does not say which DRG each rate applies to.

**Assumption:** "C-Section-Case Rate" applies to MS-DRG 783–788; "Normal Vaginal Delivery-Case Rate" applies to MS-DRG 805–807.

**Why:** These are the MS-DRG cesarean and vaginal delivery groups. This is my mapping, not something the hospital states. 805–807 also covers vaginal deliveries with complications, which a "normal" rate may not be meant for.

**Impact:** Every Sutter tier-1 cell rests on this mapping. Confirm with Stephen.

## 2026-10-26 — Sutter case rates are a ceiling, not a fixed price

**What I found:** The contracts also include `[Lesser Than Charges paid at %: 100.00]` and a stop-loss clause (e.g. United: charges above $802,232 paid at 55% of billed charges).

**Assumption:** The hospital is paid the case rate or billed charges, whichever is lower. Stop-loss only applies to extreme cases and is ignored for a typical delivery.

**Impact:** Show Sutter case rates as "up to $X," not "$X."

## 2026-10-26 — Same payer, two plan spellings

**What I found:** United at Alta Bates appears as both `Hmo / Ppo` and `Hmo/Ppo`; Aetna at CPMC appears as both `HMO / PPO` and `HMO/PPO`. For United, the two contract texts are nearly identical: `Hmo / Ppo` has one extra line (`Step Down-Per Diem: 15096`), and both list the same delivery rates (C-section 29,174; vaginal 18,918). Aetna at CPMC: the two contract texts are identical (checked with COUNT(DISTINCT) = 1), so that pair is one contract published twice. United at Alta Bates is not.

**Assumption:** These are separate contracts, not duplicates, so keep both rows. For the delivery comparison, if both spellings give the same rate, show it once. If they disagree, show both and flag the cell.

**Impact:** The plan-name matching key will treat them as one plan, so the check for disagreement has to run after matching.

## 2026-10-26 — One plan, two rows for the same DRG (dollar row + explanation row)

**What I found:** At Alta Bates, 7 of 8 Medicare Advantage plans have two rows for DRG 807: a `fee schedule` row with a dollar amount (e.g. United: $8,459.78) and an `other` row whose text explains it (`[MSDRG Base Rate: 100% of Medicare]`).

**Assumption:** These describe the same payment. Use the row with a dollar amount; the text row is supporting detail.

**Impact:** Alta Bates's 29 DRG 807 rows cover 22 distinct payer/plan names, not 29. 17 of its 39 payer/plan pairs have no DRG 807 row and fall to a lower tier.

## 2026-10-26 — Scope: the mother's stay only

**What I found:** Newborn care is priced separately (e.g. `Normal Newborn-Per Diem: 2844`, plus nursery and NICU levels).

**Assumption:** The comparison covers the mother's facility charges only. Newborn care (MS-DRG 795 and nursery per diems) is excluded.

**Impact:** The page must say this, or users will read the number as the full cost of having a baby.

## Open questions
- Revenue codes appear both with and without a leading zero (71 codes).
  Plan: left-pad to 4 digits. Not implemented yet.
- Confirm delivery DRGs in the FY2027 MS-DRG definitions manual, including
  whether other vaginal-delivery MS-DRGs (768, 796–798) should count, and the
  Medi-Cal APR-DRG version for the current fiscal year.
- ZSFG has maternity component lines (C-section time, labor per hour,
  L&D room per diem) beyond "HC Non C-Section Procedures." Ask Stephen whether
  these were excluded on purpose.
- 288 slot-1 codes labeled LOCAL look like CPT codes. Needs spot-checking
  before reclassifying.
- Kaiser SF reports version 3.0.1, but the CMS repo shows 3.0.0 as latest.
  Check the repo's tags/releases for a 3.0.1 before deciding whether the file
  mislabels its version.
- Kaiser SF DRG rates are labeled "per diem" with Day 1 / Day 2-3 / Day 4+ tiers,
  while the notes call them a "case rate." Decide which fallback tier this is.
- Aetna (CPMC) lists Normal Newborn-Case Rate = 20,635, identical to its
  Normal Vaginal Delivery rate; United (Alta Bates) prices newborns at a
  2,844 per diem. Ask Stephen whether this looks like a data-entry copy.
