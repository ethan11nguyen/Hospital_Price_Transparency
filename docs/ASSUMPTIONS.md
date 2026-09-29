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

