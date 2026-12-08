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

**Impact:** Every Sutter tier-1 cell rests on this mapping. Confirm with the reviewer.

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

## 2026-11-03 — Sutter delivery rows: medians and counts

**What I found:** Both Sutter files have all 15 delivery-related MS-DRGs, always in code slot 1: 768, 783–788, 794–798 and 805–807 (21 rows per DRG at CPMC Van Ness, 29 at Alta Bates). Across those rows, CPMC has a median on 85 of 315 rows and Alta Bates on 70 of 435. Only 4 rows at CPMC and 7 at Alta Bates have a count of 30 or more. For Blue Shield HMO/PPO, no delivery row at either hospital reaches 30: every populated median has a count of "1 through 10." Anthem's algorithm text does not match the `C-Section-Case Rate:` / `Normal Vaginal Delivery-Case Rate:` pattern at either hospital.

**Assumption:** A median counts as a validation reference only when its count is 30 or more (the reviewer's minimum). So the hospital file's own median cannot validate Blue Shield HMO/PPO, and Blue Shield's TiC rate is the only independent reference.

**Why:** A median built from 1–10 claims can be moved by one unusual case, and hospitals report any count from 1 to 10 as the text "1 through 10," so the real count is unknown.

**Impact:** Validation for Blue Shield HMO/PPO depends on the TiC files (see AC-1 below). These medians were viewed before AC-1 was written, so AC-1 keeps the reviewer's thresholds unchanged instead of setting them after seeing data. Anthem's text needs inspecting before Anthem can be used.

## 2026-11-03 — Validation scope for the first pass

**Assumption:** Rates parsed from algorithm text are checked against an independent source before they count as DRG case rates (tier 1). If TiC validation is feasible, the prototype waits for it; if not, the prototype shows the parsed rates labeled "not yet verified."

**Why:** The reviewer's plan (10/28) makes validation the gate for tier 1, and TiC is the only reference available for Blue Shield HMO/PPO (entry above). A size check showed a targeted TiC approach is feasible (next entry).

**Impact:** The prototype is delayed by however long validation takes. Accepted trade-off: the Sutter cells will carry an actual validation result instead of a placeholder label.

## 2026-11-03 — Data source: Blue Shield of California TiC files

**What I found:** Blue Shield of California publishes its Transparency in Coverage (TiC) files through a HealthSparq portal linked from its machine-readable files page. The table of contents (`2026-11-01_Blue-Shield-of-California_index.json.gz`, 75.3 MB, downloaded 2026-11-03 to `data/raw/tic/`) lists 1,683 in-network files totaling 1,673.6 GB compressed, from three hosts: 741 files at `bsca.mrf.bcbs.com`, 939 at `mrf.healthsparq.com` and 3 at `mrfstore.uhc.com`. The largest file in the `bsca.mrf.bcbs.com` group belongs to Anthem Blue Cross and Blue Shield Indiana ("Blue Access" network). In Blue Shield of California's own files, each file is a single network, and the provider list (`provider_references`, with NPIs and tax IDs) comes before the rates, taking only 3–4 MB to read. The 880 gzipped network files carry 150 distinct network names, and none is named "Blue Shield HMO/PPO." Sutter appears as NPI 1740348929 (CPMC Van Ness) and 1639523004 (Alta Bates), both under tax ID 94-0562680.

**Assumption:** The `bsca.mrf.bcbs.com` files are other states' Blue plans' networks and are excluded. Only Blue Shield of California's own files (`mrf.healthsparq.com`) are searched.

**Why:** A California hospital's Blue Shield contract should not be in another state's Blue network file. Downloading all 1.67 TB is impractical; reading each file's provider list and then only the chosen networks' rates is not.

**Impact:** Validation streams only the networks chosen in AC-1. The download links in the index are signed and expire on 2026-12-21; after that, use the next monthly index. The shared tax ID is evidence, not proof, that both hospitals' Blue Shield rows come from one Sutter system contract (the reviewer's step 5).

## 2026-11-08 — Algorithm-text case rates are a staging tier (revises 2026-10-25)

**What I found:** Sutter's delivery case rates have methodology `other` and are written in the `negotiated_algorithm` text, so they do not meet the 2026-10-25 tier-1 definition (methodology "case rate").

**Assumption:** A rate parsed from algorithm text gets `rate_source = algorithm_text_parsed` and is shown as "not yet verified." It moves into tier 1 only after it passes AC-1. Each such rate also carries `drg_assignment` and `comparability`, plus the raw algorithm text, file name, `last_updated_on`, row id and a hash of the matched text.

**Why:** The reviewer's recommendation (10/28): moving these rates into tier 1 early would make every comparison trust an unchecked parse, while keeping them separate forever would special-case Sutter everywhere.

**Impact:** "Not yet verified" does not mean unknown. If validation fails or is inconclusive, the parsed rate still appears in the comparison, with that label.

## 2026-11-08 — DRG mapping confirmed (refines 2026-10-26)

**What I found:** The reviewer confirmed the core mapping: "C-Section" covers MS-DRG 783–788 and "Normal Vaginal Delivery" covers 805–807 (vaginal delivery without sterilization or D&C), valid for the FY2019 and later grouper.

**Assumption:** 768 and 796–798 (vaginal delivery with another O.R. procedure, or with sterilization or D&C) use the vaginal rate only when the text names no separate rate; they are tagged `inferred`, counted separately, and do not affect validation. 794–795 (newborn) are never covered by a delivery rate. If the contract text names a stop-loss threshold and a percent-of-charges reversion, both are captured; if not, the MCC rows (783, 786, 805) are marked `outlier_exposed`. Output is stamped with the MS-DRG grouper version (not yet confirmed; see Open questions).

**Why:** These are the reviewer's rules (10/28).

**Impact:** `drg_assignment = analyst_mapping_v1` on every Sutter row, including DRG 807, because the same contract text appears on every DRG row.

## 2026-11-08 — AC-1: validation rule for Blue Shield HMO/PPO

**What I found:** The hospital files' medians can't validate Blue Shield HMO/PPO (2026-11-03), and no Blue Shield TiC network is named like Sutter's "Blue Shield HMO/PPO" label (2026-11-03). This rule was written before any TiC rates were viewed.

**Assumption:**
- Scope: CPMC Van Ness and Alta Bates, Blue Shield HMO/PPO, `analyst_mapping_v1`. Rows that decide the result: MS-DRG 783–788 (C-section rate) and 805–807 (vaginal rate). 768 and 796–798 are reported but don't decide it.
- Reference: Blue Shield of California's TiC negotiated rate for the same facility NPI and MS-DRG.
- Network matching: Sutter's "Blue Shield HMO/PPO" is matched to Blue Shield of California's general commercial HMO and PPO networks: no employer or organization name in the network name, and excluding IFP, FEP, Medicare/Med Supp, CCSF, EPO and ancillary networks. Networks are chosen by name, never by rate. Sample, chosen before viewing any rates: `1251_HMO POS 2014`, `1013_Commercial HMO`, `1120_PPO`, `1116_PPO`.
- Tolerance: a rate passes when it is within 5% of the reference or within $500, whichever is wider (the reviewer's thresholds, unchanged).
- MCC rows (783, 786, 805): a reference above the parsed rate is `outlier_exposed` and excluded only if the contract text names a stop-loss provision; otherwise it is a failure.
- Outcomes: (a) the sampled networks agree with each other and with the parsed rate, within tolerance, on every deciding row at both hospitals: pass, and the rates move into tier 1. (b) They agree with each other but not with the parsed rate: fail, logged as a finding and reported to the reviewer. (c) They disagree with each other, or Sutter is missing from them: inconclusive. In (b) and (c) the parsed rates stay, labeled "not yet verified."
- Record per row: network, reference value, difference in dollars and percent, verdict, Sutter file `last_updated_on` and TiC file date. Each run is dated and named "AC-1 v1."

**Why:** The reviewer's AC-1 (10/28), adapted to the data. Matching networks by name rather than by which rate agrees keeps the check from passing by construction. The sample covers two HMO and two PPO networks, so a 3–1 split is still informative.

**Impact:** The TiC extraction runs only on the four sampled networks. Its result decides whether Sutter's Blue Shield HMO/PPO cells are tier 1 or "not yet verified" in the prototype.

## 2026-11-09 — AC-1 v1 run report: Blue Shield HMO/PPO (result: FAIL)

**What I found:** Ran `src/tic_sutter_rates.py` (commit `c6813fd`) on the four sample networks from the 2026-11-08 AC-1 entry, using the Blue Shield of California TiC index dated 2026-11-01. One file per network, the alphabetically first by name: `1251-Blue-Shield-of-California` (1251_HMO POS 2014), `1013-Blue-Shield-of-California` (1013_Commercial HMO), `1120-201751121` (1120_PPO) and `1116-202714444` (1116_PPO). Networks 1120 and 1116 exist only as per-employer copies, so these files stand in for them. Sutter was in all four networks: CPMC Van Ness as NPI 1740348929 and Alta Bates as NPI 1639523004, both under tax ID 94-0562680. Each network had 26 Sutter delivery-DRG rates (104 rows in `data/processed/tic_sutter_rates_2026-11-01.csv`), all MS-DRG version "2026", fee-for-service, negotiated, institutional, expiration 9999-12-31. Sutter files' `last_updated_on`: 2026-04-01.

The four networks agree exactly on every DRG at both hospitals:

| Blue Shield TiC rate | CPMC Van Ness | Alta Bates | MS-DRGs |
|---|---|---|---|
| Same as parsed vaginal rate | 21,469 | 23,436 | 807 |
| Same as parsed C-section rate | 33,176 | 36,581 | 785, 788, 805, 806 |
| Not in Sutter's text | 54,209 | 59,798 | 768, 783, 784, 786, 787, 796, 797, 798 |

Per-row verdicts against `analyst_mapping_v1` (difference = TiC − parsed; percent = difference / TiC):

| MS-DRG | CPMC difference | Alta Bates difference | Verdict |
|---|---|---|---|
| 785, 788, 807 | 0 | 0 | pass |
| 783, 786 (MCC) | +21,033 (38.8%) | +23,217 (38.8%) | `outlier_exposed`, excluded (stop-loss is named) |
| 805 (MCC) | +11,707 (35.3%) | +13,145 (35.9%) | `outlier_exposed`, excluded |
| 784, 787 | +21,033 (38.8%) | +23,217 (38.8%) | fail |
| 806 | +11,707 (35.3%) | +13,145 (35.9%) | fail |

Result: outcome (b), FAIL. The sampled networks agree with each other but not with the parsed rate on six rows that decide the result (784, 787 and 806 at both hospitals).

**Assumption:** Per AC-1 v1, Sutter's parsed Blue Shield HMO/PPO rates stay labeled "not yet verified," and this result is reported to the reviewer. How to respond (a revised mapping, what the prototype shows) is a separate decision, logged when it's made.

**Why:** The rule was committed before any TiC rate was viewed (`08cedd7`), so its result is recorded as written, before deciding what to change.

**Impact:** The result points at the mapping, not the extraction or the comparison. The extraction is confirmed because Blue Shield's files contain exactly the four parsed rates. The comparison is supported because four separately chosen networks agree exactly and Sutter's NPIs and tax ID match. The mapping is wrong for deliveries with complications: Blue Shield pays the C-section rate for vaginal deliveries with complications (805, 806) and a third, higher rate for C-sections with complications (783, 784, 786, 787) and for 768 and 796–798. Two caveats. First, the MCC exclusion was designed for medians pushed up by stop-loss; with a TiC reference, a higher number is a different contracted rate, not a stop-loss outlier, so the exclusion fired as written but its premise doesn't hold here. The verdict doesn't depend on it, since the six non-MCC rows fail on their own. Second, a follow-up check after the run: Sutter's own Blue Shield HMO/PPO medians (all counts "1 through 10," so below the 30-claim minimum and not usable under AC-1) equal 0.9684 of the TiC rate on 11 of the 15 rows that have a median, including 784, 786, 787, 805 and 806, where they are about 1.5–1.6 times the `analyst_mapping_v1` rate. The exceptions (CPMC 768, 787, 788; Alta Bates 768) are below the TiC rate. This supports the TiC structure from Sutter's own data, but only as a supporting observation.

## 2026-11-09 — Response to AC-1 v1: mapping v2 and AC-1 v2 (revises 2026-11-08)

**What I found:** AC-1 v1 failed (entry above). Blue Shield's TiC files contain exactly the four parsed rates, four separately chosen networks agree to the dollar, and Sutter's NPIs and tax ID match. So the extraction and the comparison hold, and the failure comes from the DRG mapping. Sutter's own Blue Shield HMO/PPO medians (counts "1 through 10") sit at 0.9684 of Blue Shield's tiered rate on 11 of 15 rows, which supports the TiC structure from the hospital's side.

**Assumption:**
- Mapping v2 (`analyst_mapping_v2`), Sutter Blue Shield HMO/PPO only: MS-DRG 807 → vaginal rate; 785, 788, 805, 806 → C-section rate; 768, 783, 784, 786, 787, 796–798 → the third rate (54,209 at CPMC Van Ness, 59,798 at Alta Bates). Source: Blue Shield's TiC files, supported by Sutter's medians. Because v2 came from the TiC files, those files can't also validate it; independent confirmation (from the reviewer or Sutter) is still pending.
- AC-1 v2, decided after seeing the v1 results: a row is accepted when Blue Shield's TiC rate exactly matches the rate parsed from Sutter's text. For Blue Shield HMO/PPO that is 807 and 788 at both hospitals (785 also matches but is a sterilization DRG). In the prototype these show as "matches Blue Shield's published rate."
- Complicated deliveries for Blue Shield HMO/PPO are shown from the TiC files with `rate_source = tic_negotiated`, labeled as Blue Shield's published rate, never presented as the hospital's.
- Other payers (no TiC file checked): show only uncomplicated vaginal (807) and C-section (788) from their contract text, labeled "not yet verified." Cells for deliveries with complications say the rate isn't published, because Blue Shield's data shows complications can change which rate applies.

**Why:** v1's all-or-nothing rule correctly flagged the mapping, but the rows that matched exactly are the two a typical patient compares first. Showing them as matched, and everything else with its source stated, follows the reviewer's rule to always say which number is which. Recording that v2 was decided after the v1 results keeps the pre-registration honest.

**Impact:** The prototype can show uncomplicated vaginal and C-section rates for Blue Shield HMO/PPO at both Sutter hospitals as matched. The page also needs to say that complications can raise the price, for a vaginal delivery up to the C-section rate. To ask the reviewer: where the third rate comes from, whether per-row acceptance is acceptable, and whether TiC rates can be shown where the hospital's file doesn't publish them.

## 2026-11-09 — Prototype plans, hospitals and cell rules

**What I found:** Of the Sutter plans, Anthem (HMO/PPO and Individual) publishes no delivery rate: its text lists "MSDRG Base Rate: Fee Schedule" with no dollar amount. No Medi-Cal plan has a published delivery number at more than one hospital. Anthem, Health Net, SF Health Plan and Health Plan of San Mateo (CPMC) Medi-Cal rows say only "Payer leverages state specific Medicaid payment methodology" with no dollar amount. Alameda Alliance (Alta Bates only) has a case rate of 10,374 covering 3 days for a vaginal delivery or 4 days for a C-section, then 3,869 per extra day. Contra Costa (Alta Bates only) has a 3,453 per diem for both. Health Plan of San Mateo at Alta Bates is 28% of billed charges. ZSFG's Medi-Cal payers are Anthem, SF Health Plan, Partnership Health Plan and an SF Health Network entry; Kaiser SF's file lists only Kaiser plans. CPMC's "state methodology" rows link to Washington State's Medicaid site (`hca.wa.gov`), while Alta Bates's identical rows link to California's (`dhcs.ca.gov`); likely a copy error in CPMC's file.

**Assumption:**
- Commercial plan: Blue Shield HMO/PPO, the only plan validated against the insurer's own files (2026-11-09 entries above).
- Medi-Cal plan: San Francisco Health Plan, the only Medi-Cal plan with a published delivery number at ZSFG, the anchor hospital. It is also listed at CPMC Van Ness.
- Hospitals: ZSFG, CPMC Van Ness, Alta Bates, Kaiser SF.
- Cells. Blue Shield HMO/PPO: ZSFG "hospital doesn't publish a rate for this plan"; CPMC Van Ness 21,469 vaginal / 33,176 C-section and Alta Bates 23,436 / 36,581, each marked "matches Blue Shield's published rate"; Kaiser SF "Kaiser SF's file lists only Kaiser plans." SF Health Plan: ZSFG $4,502.77 per day × expected days (tier 2, pending the checks below); CPMC Van Ness "paid under the state Medi-Cal method; no dollar amount published"; Alta Bates "not listed in this hospital's file"; Kaiser SF as above.
- Every Blue Shield cell notes that complications can raise the price, for a vaginal delivery up to the C-section rate. Every cell shows its source and the file's `last_updated_on`.
- No reconstructed Medi-Cal estimates in the first pass.

**Why:** Each plan is chosen for evidence in our own data: Blue Shield for validation, SF Health Plan for coverage of the anchor hospital. A reconstructed Medi-Cal estimate would rest on an unpublished assumption (that the managed-care plan pays exactly the state formula) and on a severity level a patient can't know in advance. Wording for Kaiser states what the file shows, not a network rule we haven't checked.

**Impact:** 2 of 8 Medi-Cal cells and 4 of 8 Blue Shield cells carry a dollar figure; the rest state why there isn't one. Before building: confirm what ZSFG's $4,502.77 per diem covers (whole stay = tier 2; labor and delivery room only = partial approximation, tier 3), which of ZSFG's two SF Health Plan entries to use, and a citable source for expected length of stay. Ask the reviewer whether a state-formula estimate for Medi-Cal is worth adding.

## 2026-11-09 — SF Health Plan at ZSFG: per diem scope, payer entry and length of stay

**What I found:** For `SAN FRANCISCO HEALTH PLAN [4000]`, ZSFG lists the same $4,502.77 per diem on 13 inpatient room types (including "HC Labor and Delivery Semi-Private," "HC L&D/Observation/Postpartum," med/surg, ICU, psych and nursery), even though their gross charges range from $4,177 to $22,460. Every inpatient rate for this payer is a per diem (16 inpatient rows plus 2 "both"); none of its inpatient drugs, labs or supplies has a separate price. The other entry, `SAN FRANCISCO HEALTH PLAN - NON-CHN [5031]`, has only outpatient fee-schedule rows (459).

**Assumption:** Use `SAN FRANCISCO HEALTH PLAN [4000]`. Treat $4,502.77 as an all-inclusive daily rate for the mother's inpatient stay (tier 2: per diem × days). For days, use the federal minimum covered stay: 2 days for a vaginal delivery, 4 days for a C-section (48 and 96 hours). The ZSFG cells read: $4,502.77 per day; $9,005.54 at the 2-day minimum for a vaginal delivery; $18,011.08 at the 4-day minimum for a C-section; each extra day adds $4,502.77.

**Why:** One flat rate across very different room types, with no separately priced inpatient extras, is the pattern of an all-inclusive per diem. The file doesn't say so, so it stays an assumption: missing inpatient extras could also mean they just aren't published. The federal minimum is a legal standard in whole days, stable and easy to explain. Alternatives considered: 2020 averages for employer-insured patients (2.85 vaginal / 3.99 C-section days, Health Care Cost Institute) and 2009 national averages (1.9 / 3.5 days, AHRQ HCUP Statistical Brief #131).

**Impact:** The figures are a floor, not a typical stay; the page must say so, and show the per-day rate so readers can scale it. If the per diem turns out not to cover the whole stay, these cells drop to tier 3 (labeled approximation).

## 2026-11-09 — Prototype display: tier, wording, medians, file dates (refines 2026-11-09)

**What I found:** Reviewing the first output of `src/build_prototype.py`: the page showed tiers only in a legend, not in each cell; ZSFG's Blue Shield cells said "doesn't publish a rate" although ZSFG doesn't list Blue Shield at all (the legend's "not available" case, worded like SF Health Plan at Alta Bates); and no medians were shown. Blue Shield HMO/PPO has medians on the rows the prototype uses, all with count "1 through 10": CPMC Van Ness 807 $20,791 and 788 $26,483; Alta Bates 807 $22,696 and 788 $35,426. ZSFG's SF Health Plan per diem row has no median and a blank count.

**Assumption:**
- Every cell shows its tier.
- ZSFG's Blue Shield cells read "Not listed in this hospital's file" (tier: not available), replacing "This hospital doesn't publish a rate for this plan" from the earlier entry.
- Where a cell's source row has a median, it is shown on a smaller line with its count band, e.g. "median paid $20,791 (few: 1–10 claims)." No median is shown when the count is "0" or blank.
- The Blue Shield check is dated: "matches Blue Shield's published rate (Nov 2026 file)."

**Why:** The reviewer's brief asks for the fallback tier on every cell, the median beside the negotiated amount where it exists, and the count as none/few/many. Medians from 1–10 claims are thin, so they're shown smaller and labeled with the count rather than hidden. Identical situations get identical wording.

**Impact:** CPMC Van Ness's C-section median ($26,483) is about 80% of the case rate, likely because of the lesser-of-charges term; the "Up to" note covers it. No amounts change.

## 2026-12-06 — Corrections from an independent re-check (corrects 2026-10-26 and an open question)

**What I found:** An independent reload of all four files and a re-derivation of the logged numbers found two things to correct here.
- 2026-10-26 (one plan, two rows): Alta Bates names **38** payer/plan pairs, not 39. The 39th was the blank payer on the gross/cash rows. **16 of 38** pairs have no DRG 807 row, not 17 of 39. The 29 rows and 22 names are correct.
- Open question on ZSFG's slot-1 `LOCAL` codes: all 293 slot-1 `LOCAL` rows carry the same code in slot 2 typed `CPT` (e.g. `57160` on 3 rows). Nothing is mislabeled in a way that loses information; the hospital repeated the CPT code in the slot where the CDM code normally sits.

**Impact:** No prototype number changes. The `LOCAL` question is closed and removed from Open questions; the earlier entries stay as written.

## 2026-12-06 — Kaiser SF DRG day tiers are per-day rates

**What I found:** Every Kaiser SF MS-DRG has three rates per plan, noted "Day 1 rate," "Day 2-3 rate" and "Day 4+ rate," with methodology `per diem` and a note that calls it a "case rate … based on DRG and length of stay." The file doesn't say whether "Day 2-3" is paid for each of days 2 and 3, or once for a 2–3 day stay.

**Assumption:** Each tier is a per-day rate: the Day 1 rate for the first day, the Day 2-3 rate for each of days 2 and 3, and the Day 4+ rate for each day from day 4.

**Why:** Two facts from the file. (1) Read as a total, a 2-day vaginal stay (MS-DRG 807, COMMERCIAL) would cost $8,353, half the 1-day price of $16,706; a longer stay would cost less. (2) The later tiers are exact fractions of Day 1 (807: 50% and 40%; 788: 15% and 15%), the shape of a per-day schedule, and methodology says `per diem`. This is my reading, not something Kaiser states.

**Impact:** No Kaiser delivery price is computed yet. Any future Kaiser cell needs this rule plus an explicit length of stay, and shows its tier. Kaiser COMMERCIAL DRG rates also include professional services, so they are not like-for-like with Sutter's facility-only case rates. See `docs/data_quality/kaiser_sf.md` §5.

## 2026-12-06 — Alta Bates: the pairs with no DRG 807 row are modifier-only spellings (refines 2026-10-26 and the correction above)

**What I found:** Of Alta Bates's 38 payer/plan spellings, 22 carry rates and 16 appear only on modifier rows (20 rows each, no rate). The 16 pairs with no DRG 807 row are exactly those 16 modifier-only spellings, mostly upper-case versions of the rate-carrying names (e.g. `HMO/PPO` vs. `Hmo/Ppo`). All 22 rate-carrying pairs have DRG 807 rows.

**Assumption:** Count payer/plan pairs only where a rate exists.

**Why:** A spelling that appears only on modifier rows is not a separate contract.

**Impact:** The 2026-10-26 line "fall to a lower tier" is wrong: no Alta Bates contract lacks a delivery row. No prototype number changes. See `docs/data_quality/altabates.md` §3.2.

## Open questions
- Revenue codes appear both with and without a leading zero (71 codes).
  Plan: left-pad to 4 digits. Not implemented yet.
- Confirm delivery DRGs in the FY2027 MS-DRG definitions manual, including
  whether other vaginal-delivery MS-DRGs (768, 796–798) should count, and the
  Medi-Cal APR-DRG version for the current fiscal year.
- ZSFG has maternity component lines (C-section time, labor per hour,
  L&D room per diem) beyond "HC Non C-Section Procedures." Ask the reviewer whether
  these were excluded on purpose.
- Kaiser SF reports version 3.0.1, but the CMS repo shows 3.0.0 as latest.
  Check the repo's tags/releases for a 3.0.1 before deciding whether the file
  mislabels its version.
- Kaiser SF DRG rates are labeled "per diem" with Day 1 / Day 2-3 / Day 4+ tiers,
  while the notes call them a "case rate." The tiers are read as per-day rates
  (2026-12-06); still decide which fallback tier this is and the length of stay.
- Aetna (CPMC) lists Normal Newborn-Case Rate = 20,635, identical to its
  Normal Vaginal Delivery rate; United (Alta Bates) prices newborns at a
  2,844 per diem. Ask the reviewer whether this looks like a data-entry copy.
- Blue Shield pays a third delivery rate (54,209 at CPMC Van Ness, 59,798 at Alta Bates) that is not
  in Sutter's published text. Find its source (possibly the "MSDRG Base Rate: Fee Schedule" term,
  though it's identical across 8 DRGs). Ask the reviewer.
- Blue Shield's medians in Sutter's files sit at 0.9684 of the contracted rate on most delivery rows.
  Find out what the 3.16% gap is (e.g. a payment adjustment) before using medians anywhere.
