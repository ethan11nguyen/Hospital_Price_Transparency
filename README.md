# Can you compare what a delivery costs? Testing hospital price-transparency files

Since 2021 every U.S. hospital must publish a machine-readable file of its prices, including the
rates it has negotiated with each insurer. This project asks a simple question of four Bay Area
hospitals' files: **can a patient use them to compare the hospital cost of a vaginal delivery and
a C-section, for their own insurance plan?**

Short answer: mostly not yet. Of 16 plan × hospital × delivery-type combinations I tried, **6 have
any published dollar figure and only 4 can be compared across hospitals.** The rest of this page
is how I got there and how far each number can be trusted.

## What's here

| | |
|---|---|
| `src/load_mrf.py` | Loads a CMS v3.0 hospital file (tall or wide CSV layout), cleans it in explicit steps |
| `src/build_db.py` | Builds one DuckDB database from all four files: 1,099,171 charge rows |
| `src/tic_sutter_rates.py` | Pulls an insurer's own published rates (Transparency in Coverage) for a cross-check |
| `src/build_prototype.py` | Builds the comparison table, one cell per hospital × plan × delivery type |
| `src/dq_checks.py` | Runs 26 data-quality checks on one hospital's file (read-only SQL) and writes the numbers with the query beside each |
| `docs/prototype_delivery.md` | **The result:** the comparison, with a tier and file date on every cell |
| `docs/ASSUMPTIONS.md` | Every decision that could have gone another way, dated, including the ones I got wrong |
| `docs/data_quality/` | What each hospital's file contains, checked against the CMS data dictionary, one report per hospital |
| `docs/CONCEPTS.md` | Plain-language notes on the domain (DRGs, case rates, per diems, tall vs. wide) |

## Data

Four hospitals' standard-charge files, downloaded from each hospital's own website between
September and November 2026:

| Hospital | Layout / version | File dated | Rows after loading |
|---|---|---|---:|
| Zuckerberg San Francisco General (ZSFG) | tall, v3.0.0 | 2026-03-19 | 14,320 |
| Kaiser Foundation Hospital – San Francisco | wide, v3.0.1 | 2026-04-01 | 985,608 |
| CPMC – Van Ness Campus (Sutter) | tall, v3.0.0 | 2026-04-01 | 43,767 |
| Alta Bates Summit – Alta Bates Campus (Sutter) | tall, v3.0.0 | 2026-04-01 | 55,476 |

Plus Blue Shield of California's Transparency in Coverage files (index dated 2026-11-01), used once
as an independent check.

Raw files are not in this repo (too large, and hospitals republish them). Source pages, original
file names and (for three of the four) MD5 hashes are in `docs/ASSUMPTIONS.md`. Each hospital's file was downloaded twice,
between 18 and 110 days apart, and was byte-identical both times.

## Approach

1. **Load faithfully.** Everything is read as text first, so codes keep their leading zeros and a
   blank stays different from a zero. Prices are converted in a separate step that stops on a value
   that isn't a number.
2. **Describe before using.** For each file: which code types and payers it has, whether it
   publishes a cash discount, how many rows have a median paid amount and how many claims are behind
   it, and where the file departs from the CMS definitions. The checks run as one command per
   hospital (`src/dq_checks.py`).
3. **Write the assumption down, then test it.** The key assumption (which billing codes a text-only
   rate applies to) got a pass/fail rule, with tolerances set by the project's reviewer, that was
   committed before I looked at the data that would test it. (The commit history timestamps
   the rule before the test.)
4. **Label every number.** Each cell in the comparison says what kind of price it is (a flat rate
   for the stay, a daily rate times days, or nothing published), where it came from, and the
   file's date.

## Key findings

**1. The two hospitals with usable delivery prices publish them as free text.** At both Sutter
hospitals the delivery rates are not in the dollar field. They sit in a contract-terms text field,
e.g. `[C-Section-Case Rate: 33176] [Normal Vaginal Delivery-Case Rate: 21469]`, and the same text
is repeated on every delivery billing-code row. The file gives two numbers and does not say which
codes each one covers.

**2. Parsing the text was right; my mapping of rates to codes was wrong, and a pre-written test
caught it.** I assumed the "C-section" rate covered all C-section codes (MS-DRG 783–788) and the
"vaginal" rate all vaginal-delivery codes (805–807). Blue Shield's own published rates contain
exactly the two parsed amounts, but show three rates, not two:

| Blue Shield's rate (CPMC Van Ness / Alta Bates) | Applies to |
|---|---|
| $21,469 / $23,436 | Vaginal delivery without complications (807) |
| $33,176 / $36,581 | C-section without complications (785, 788) **and** vaginal delivery with complications (805, 806) |
| $54,209 / $59,798 (not in the hospital's delivery text) | C-section with complications (783, 784, 786, 787) and a few other delivery codes |

My mapping would have underpriced a complicated delivery by up to $23,217. The test failed as
written and is logged as a failure; the revised mapping is logged as a decision made after seeing
the results, and is still waiting for confirmation from a second source.

**3. Six of sixteen cells have a number.** For Blue Shield HMO/PPO, CPMC Van Ness is 8.4% below
Alta Bates for an uncomplicated vaginal delivery and 9.3% below for an uncomplicated C-section; a
C-section costs 55–56% more than a vaginal delivery at each. For San Francisco Health Plan
(Medi-Cal), only ZSFG publishes anything usable: a $4,502.77 daily rate. The other ten cells are
empty for a stated reason: the hospital doesn't list the plan, or lists it and publishes no dollar
amount.

**4. File quality varies in ways that matter.** Examples, each with its query in the reports:
ZSFG's "maximum negotiated rate" column equals the true maximum on 16 of 14,320 rows (it holds the
list price); ZSFG stores 71 revenue codes both with and without a leading zero; CPMC's Medi-Cal rows
point to Washington State's Medicaid site, where Alta Bates's identical rows point to California's;
three of the four files publish no cash discount; Kaiser's file puts 40,071 median amounts beside a
claim count of 0, which the CMS rules say not to do.

## What the data can and can't answer

| Question | Answer |
|---|---|
| What has insurer X negotiated for billing code Y at one hospital? | Often yes |
| What is the hospital cost of an uncomplicated delivery under Blue Shield HMO/PPO at the two Sutter hospitals? | Yes, as a ceiling ("up to": the contract pays the rate or billed charges, whichever is lower) |
| The same for a Medi-Cal plan across hospitals? | No. No Medi-Cal plan has a published delivery amount at more than one of these four hospitals |
| What will a patient pay out of pocket? | No. These are contract rates between hospital and insurer, before deductibles and coinsurance |
| The total cost of having a baby? | No. Facility charges for the mother only; no physician fees, no newborn care |
| What was typically paid? | Rarely. Where a median allowed amount exists beside a delivery price shown here, it rests on 1–10 claims |

## Run it

Requires conda. From the project root:

    conda create -n zsfg -c conda-forge --override-channels python=3.11 pandas duckdb ijson -y
    conda activate zsfg

    # download the four hospital files into data/raw/ (names and sources: docs/ASSUMPTIONS.md)
    python src/build_db.py            # builds data/processed/mrf.duckdb from the raw files
    python src/tic_sutter_rates.py    # insurer rates; slow (~3 h), needs internet; links expire 2026-12-21
    python src/build_prototype.py     # writes docs/prototype_delivery.md
    python src/dq_checks.py kaiser    # data-quality numbers for one hospital (zsfg, kaiser, cpmc, altabates)

Hospitals republish their files, so a fresh download may not match mine; compare MD5 hashes with
the ones in `docs/ASSUMPTIONS.md`.

## Limitations

- **Four hospitals, one snapshot.** Files dated March–April 2026. Nothing here says how prices move.
- **One insurer cross-check, pulled once.** The Blue Shield rates come from a single extract of four
  networks from one insurer. Four networks agreeing is one source checked four times, not four
  confirmations.
- **The revised mapping is not independently confirmed.** It was learned from the insurer's files,
  so those files can't also validate it. Only the two uncomplicated rates are confirmed by two
  sources (hospital text and insurer file).
- **The ZSFG figures rest on two assumptions:** that the daily rate covers the whole stay (the file
  doesn't say), and a 2-day / 4-day minimum stay. They are a floor.
- **The loader is tested on these four files.** A review found edge cases it would mishandle in
  other files (for example, a wide-layout item with a cash price and no insurer rate is dropped).
  None occurs in these four.
- **Reviewed by a health-data practitioner.** The project brief, the data-quality checklist and the
  validation thresholds came from an industry reviewer; the analysis and decisions are mine.
- **Built with AI assistance.** I used an AI assistant for explanations, query review and some
  drafting, and for an independent re-derivation of the published numbers. Decisions are logged in
  `docs/ASSUMPTIONS.md`.
