# Concepts Reference

Plain-language notes on the ideas behind this project. Reread when something stops making sense.
Numbers are from ZSFG's file (`last_updated_on` 3/19/2026) unless stated otherwise.

---

## 1. The MRF file itself

**MRF** = machine-readable file. Every U.S. hospital must publish one listing its standard charges (45 CFR Part 180). CMS publishes the template: currently **v3.0.0** (checked 2026-10-25).

**Layout of a CSV MRF:**

| Rows | What they hold |
|---|---|
| 1 | Header names for hospital info (`hospital_name`, `last_updated_on`, `version`, …, attestation text) |
| 2 | The values for row 1 (one hospital record) |
| 3 | Header names for the charge table |
| 4+ | One charge per row |

Rows 1–2 and rows 3+ are two different tables stacked in one file. That's why the loader reads them separately (`nrows=1` vs. `skiprows=2`).

**Tall vs. wide:**

- **Tall** (ZSFG): one row per item × payer/plan. Payer and plan are columns (`payer_name`, `plan_name`).
- **Wide**: one row per item. Each payer/plan gets its own block of 9 columns, with the names inside the header:
  - `standard_charge|[payer]|[plan]|negotiated_dollar` (field | payer | plan | measure)
  - `median_amount|[payer]|[plan]` (measure | payer | plan)
- Wide gets reshaped to tall before cleaning. Wide also has `additional_payer_notes`, which tall doesn't.

---

## 2. The price columns

| Column | Plain meaning | Example (Tdap vaccine, CPT 90715) |
|---|---|---|
| `standard_charge\|gross` | Sticker price on the chargemaster | $336.00 |
| `standard_charge\|discounted_cash` | Price for someone paying cash (self-pay) | $336.00 (ZSFG gives no discount, on any row) |
| `standard_charge\|negotiated_dollar` | Contract rate for one payer + plan | $63.50 (Anthem FFS) · $233.66 (Anthem Delegated) |
| `median_amount`, `10th_percentile`, `90th_percentile` | What was **actually paid** on claims in the prior 12–15 months | — |
| `count` | How many claims those percentiles came from | "1 through 10" |
| `standard_charge\|min` / `\|max` | Lowest / highest negotiated rate **for this item across all payers** | should be $63.50 / $233.66 |

**Negotiated = insurance.** It's what the contract between the hospital and that insurer sets. It's not necessarily what the patient pays: deductibles and copays apply on top.

**Negotiated vs. median:** negotiated is the contract term; median is what was actually paid. They can differ a lot. Show negotiated as the main number, median beside it only where it exists.

**Medians are only required** when the rate is a percentage or algorithm. ZSFG's 83 percentage rows all have one. Blank medians on dollar-rate rows are allowed.

**Count → confidence band:**

| Raw `count` | Band | Meaning |
|---|---|---|
| `0` or blank | none | No claims. "0" requires an explanation in the notes; blank doesn't. |
| `1 through 10` | few | Small number, exact count hidden for privacy |
| `11`, `12`, … | many | Enough claims to trust the median |

**What ZSFG's min/max actually contain:** not computed across payers. `max` is copied from the row's own gross charge (14,304 of 14,320 rows). `min` is usually the row's own negotiated rate. So: don't use them. Compute ranges yourself from `negotiated_dollar`.

---

## 3. Payers and plans

- `payer_name` = the insurance company / contract (e.g. `ANTHEM BLUE CROSS MEDI-CAL FFS [5001]`).
- `plan_name` = the specific plan under that payer.
- The same `plan_name` can appear under two payers with different rates (`Blue Cross Medi-Cal` under Anthem FFS *and* Anthem Delegated). The contract is **payer + plan together**.
- ZSFG has 7 payer/plan pairs: Medi-Cal plans, one commercial HMO (Canopy Health), one unclassified (NMSS).

---

## 4. Codes

| Code type | What it is | Comparable across hospitals? |
|---|---|---|
| **CPT** | Standard 5-digit procedure code (e.g. 99213 = established-patient office visit) | Yes |
| **HCPCS** | Standard codes for things CPT doesn't cover (e.g. G0463) | Yes |
| **RC** | Revenue code = billing category (e.g. 0722 labor room) | Mostly |
| **CDM** | Chargemaster code = the hospital's internal ID | No |
| **LOCAL** | Any hospital-internal code | No |
| **MS-DRG / APR-DRG** | Whole-stay categories (see §5) | Only within the same grouper |

- **Description ≠ service.** "HC Exam/Treatment Room" covers 116 rows and 34 different CPT codes. Identify a service by its code, not its description.
- **What makes a row unique:** code × setting × payer × plan.
- **Leading zeros matter.** Revenue code `0260` ≠ number `260`. That's why everything is read as text first (and why Excel's "remove leading zeros" prompt was a real warning). ZSFG writes 71 revenue codes both ways.
- **CPT descriptions are copyrighted (AMA).** Code numbers are fine to use; write your own plain-English labels instead of copying AMA's text. HCPCS Level II descriptions are public.

---

## 5. DRGs, groupers, case rates

- **Outpatient** care is billed item by item (each test, each X-ray).
- **Inpatient** stays are often paid **per stay**: the whole admission is sorted into one category based on diagnosis, procedures, and complications. That category is the **DRG**, and the flat price for it is a **case rate**.
- A **grouper** is the system that does the sorting. Two matter here:

| Grouper | Owner / user | Cesarean | Vaginal | Newborn |
|---|---|---|---|---|
| **MS-DRG** | CMS / Medicare | 783–788 (split by sterilization + complication level) | 805–807 (by complication level); also 768, 796–798 | 795 |
| **APR-DRG** | Solventum (formerly 3M) / Medi-Cal, many commercial | 540 | 560 | 640 |

- The same delivery gets different numbers in each grouper, and they don't map one-to-one. **MS-DRG vs. APR-DRG = cannot compare.**
- Plain `DRG` is also a valid code type but doesn't say which grouper → also **cannot compare**.
- Groupers update on a schedule (MS-DRG every Oct 1; Medi-Cal used APR-DRG v42.0 for 7/2025–6/2026). Verify codes before relying on them.
- ZSFG has **zero DRG rows**. Its delivery charges are itemized pieces (C-section first hour $146.17, labor per hour $58.47, room per day…), which can't be added into a real total.

---

## 6. Methodology and the fallback tiers

`standard_charge|methodology` says how a negotiated rate was set. Valid values: `case rate`, `fee schedule`, `percent of total billed charges`, `per diem`, `other`. An `other` row must explain the contract in the notes.

**Fallback tiers** = what to show when the ideal price isn't published. Every price shown is labeled with its tier.

| Tier | What | Found by |
|---|---|---|
| 1 | DRG case rate (one real price for the stay) | `MS-DRG`/`APR-DRG` + `case rate` + `inpatient` |
| 2 | Per diem × expected days | `per diem` (only if that's how the hospital prices the stay) |
| 3 | Rebuilt from itemized lines, labeled as approximation | revenue codes 0722, 012x, 017x |
| 4 | Gross + cash only: "this hospital does not publish a negotiated rate for your plan" | always |

ZSFG example: no DRGs → no tier 1. SF Health Plan has an L&D room per diem of $4,502.77 → tier 2. Anthem plans → tier 3 or 4.

**Rules:** never compare different groupers; never put a tier-2/3 estimate next to another hospital's tier-1 price without labels; show `last_updated_on` next to every price.

---

## 7. Project documents

| | Data-quality report (`docs/data_quality/<hospital>.md`) | Assumption log (`docs/ASSUMPTIONS.md`) |
|---|---|---|
| Answers | What's in this hospital's file? | What did I decide, and why? |
| Contains | Facts anyone would find with the same queries | Judgment calls someone could make differently |
| How many | One per hospital | One for the project |
| Updates | Rewritten when the file changes | Append-only; revisions get a new entry |
| Example | "`max` equals gross on 14,304 rows" | "Ignore published min/max; compute from payer rates" |

**Verify against sources, not memory.** Template details → CMS data dictionary (github.com/CMSgov/hospital-price-transparency). DRG codes → MS-DRG definitions manual (CMS) and DHCS for Medi-Cal APR-DRG. The CMS repo doesn't define DRGs.

**CMS is lenient on formatting:** spaces around pipes and capitalization differences are *not* deficiencies, and valid values are case-insensitive. The loader normalizes them for consistency, not because they're errors.

---

## 8. Tools and setup

- **Conda environment (`zsfg`)**: an isolated set of packages just for this project, so other projects can't break it and others can reproduce it. Lives in conda's folder, not the project. `conda activate zsfg` each session.
- **pandas**: reads and cleans the CSV. **DuckDB**: a SQL database in one file (`data/processed/mrf.duckdb`), Postgres-style SQL, no server. Can switch to Postgres later.
- **Run scripts from the project root.** Paths like `data/raw/...` are relative to the folder you're *in* (`pwd`), not the script's folder.
- **MD5 hash** = fingerprint of a file's exact contents. Same hash = byte-identical. Stronger than trusting `last_updated_on`.
- **The database is disposable.** `build_db.py` rebuilds it from `data/raw/` each run; fixes go in code, never in the database.
- **Git:** `git init` makes a local repo; the GitHub copy is the **remote** (`origin`). First push: `git push -u origin main`; after that, `git push`.
- **Markdown:** text diagrams need a code fence (three backticks before and after) or they collapse into one paragraph. `#` = top-level heading, `##` = section.

---

## 9. Where the loader is headed

- **Goal:** load any CSV that follows CMS v3.0 (tall or wide) into the same tables. Anything else stops with a clear error. Honest claim: "tested on ZSFG + hospitals X, Y, Z," not "works on any MRF."
- **Changes coming, in order, only when needed:**
  1. File path as a command-line argument (`python src/load_mrf.py data/raw/<file>.csv`)
  2. A `hospitals.csv` manifest that `build_db.py` reads
  3. Layout detection + wide→tall reshape (keep payer/plan names un-lowercased)
  4. Normalize valid values (code types uppercase; methodology, setting lowercase)
- **Standardized ≠ comparable.** The loader makes files consistent; the comparison logic decides what can be compared.
