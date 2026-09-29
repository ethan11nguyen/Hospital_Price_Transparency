# Assumptions & Decisions Log

## 2026-09-21 — File freshness check
Verified via MD5 hash (not just the last_updated_on field) that ZSFG's
current MRF is byte-identical to the 6/3/2026 copy. No changes in 6+
months. Treating last_updated_on as reliable for now, but flagging that
it wasn't independently useful here since the file simply hasn't moved.