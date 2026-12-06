"""Build the first-pass delivery cost comparison (prototype).

Every choice behind these cells is logged in docs/ASSUMPTIONS.md (2026-11-09 entries:
"Response to AC-1 v1", "Prototype plans, hospitals and cell rules", "SF Health Plan at ZSFG").
Inputs:  data/processed/mrf.duckdb, data/processed/tic_sutter_rates_2026-11-01.csv
Outputs: data/processed/prototype_delivery.csv  (one row per hospital x plan x delivery type)
         docs/prototype_delivery.md            (readable table)
Usage:   python src/build_prototype.py
"""
import csv
import re
from datetime import date
from pathlib import Path

import duckdb

DB = Path("data/processed/mrf.duckdb")
TIC = Path("data/processed/tic_sutter_rates_2026-11-01.csv")
OUT_CSV = Path("data/processed/prototype_delivery.csv")
OUT_MD = Path("docs/prototype_delivery.md")

HOSPITALS = {1: "ZSFG", 3: "CPMC Van Ness", 4: "Alta Bates", 2: "Kaiser SF"}
ORDER = [1, 3, 4, 2]                                   # display order
TYPES = {                                              # decisions from the log
    "vaginal":   {"drg": "807", "label": "Normal Vaginal Delivery-Case Rate", "min_days": 2},
    "c-section": {"drg": "788", "label": "C-Section-Case Rate",               "min_days": 4},
}
COMPLICATED = {"vaginal": ["805", "806"], "c-section": ["783", "784", "786", "787"]}  # mapping v2, with CC/MCC
SFHP_PAYER = "SAN FRANCISCO HEALTH PLAN [4000]"
SFHP_PER_DIEM_ROW = "HC Labor and Delivery Semi-Private"

KAISER_ONLY = "Kaiser SF's file lists only Kaiser plans"
STATE_METHOD = "Paid under the state Medi-Cal method; no dollar amount published"
NOT_LISTED = "Not listed in this hospital's file"
FIELDS = ["hospital", "file_id", "plan", "delivery_type", "ms_drg", "display", "amount", "amount_basis",
          "tier", "rate_source", "verification", "complications_amount", "complications_note",
          "median_paid", "count_band", "last_updated_on"]


def money(x):
    x = float(x)
    return f"${x:,.0f}" if x.is_integer() else f"${x:,.2f}"


def check(condition, message):
    """Stop with a clear message if a fact a cell depends on isn't true."""
    if not condition:
        raise SystemExit(f"CHECK FAILED: {message}")


def main():
    con = duckdb.connect(str(DB), read_only=True)
    updated = {fid: str(d) for fid, d in con.sql("SELECT file_id, last_updated_on FROM files").fetchall()}
    payers = {fid: {p for (p,) in con.sql(f"SELECT DISTINCT payer_name FROM charges WHERE file_id = {fid}").fetchall()}
              for fid in ORDER}

    # Facts the "no number" cells rely on
    check(not any("blue shield" in p.lower() for p in payers[1]), "ZSFG lists a Blue Shield payer")
    check(not any("san francisco health plan" in p.lower() for p in payers[4]), "Alta Bates lists SF Health Plan")
    check(all(p.upper().startswith("KAISER") for p in payers[2]), "Kaiser SF lists a non-Kaiser payer")

    # Blue Shield's own (TiC) rates: (hospital, DRG) -> set of rates across the 4 sample networks
    tic, tic_dates = {}, set()
    with open(TIC, newline="") as f:
        for r in csv.DictReader(f):
            tic_dates.add(r["tic_last_updated_on"])
            tic.setdefault((r["hospital"], r["billing_code"].lstrip("0")), set()).add(float(r["negotiated_rate"]))

    def tic_rate(hosp, drgs):
        vals = set().union(*(tic.get((hosp, d), set()) for d in drgs))
        check(len(vals) == 1, f"expected one Blue Shield TiC rate for {hosp} DRGs {drgs}, got {vals}")
        return vals.pop()

    def algorithm_text(fid, payer_like, plan_key):
        rows = con.sql(f"""
            SELECT DISTINCT c.plan_name, c.negotiated_algorithm
            FROM charges c JOIN codes k ON k.file_id = c.file_id AND k.charge_id = c.charge_id
            WHERE c.file_id = {fid} AND k.code_type = 'MS-DRG' AND k.code = '807'
              AND c.payer_name ILIKE '{payer_like}'
        """).fetchall()
        texts = {t for p, t in rows if re.sub(r"\s+", "", p or "").lower() == plan_key}
        check(len(texts) == 1, f"expected one contract text for {payer_like} {plan_key} in file {fid}, got {len(texts)}")
        return texts.pop()

    check(len(tic_dates) == 1, f"expected one TiC file date, got {tic_dates}")
    tic_month = date.fromisoformat(tic_dates.pop()).strftime("%b %Y")

    def drg_median(fid, payer_like, plan_key, drg):
        """Median paid and count band on the DRG row for this payer/plan (blank if the count is 0 or blank)."""
        found = [(med, band) for plan_name, med, band in con.sql(f"""
            SELECT c.plan_name, c.median_amount, c.count_band
            FROM charges c JOIN codes k ON k.file_id = c.file_id AND k.charge_id = c.charge_id
            WHERE c.file_id = {fid} AND k.code_type = 'MS-DRG' AND k.code = '{drg}'
              AND c.payer_name ILIKE '{payer_like}'
        """).fetchall() if re.sub(r"\s+", "", plan_name or "").lower() == plan_key]
        check(len(found) == 1, f"expected one {payer_like} {plan_key} row for DRG {drg} in file {fid}, got {len(found)}")
        med, band = found[0]
        return (med, band) if med is not None and band in ("few", "many") else ("", band or "")

    rows = []

    def add(fid, plan, dtype, display, **kw):
        row = {k: "" for k in FIELDS}
        row.update(hospital=HOSPITALS[fid], file_id=fid, plan=plan, delivery_type=dtype,
                   display=display, last_updated_on=updated[fid], **kw)
        rows.append(row)

    # ---- Blue Shield HMO/PPO ----
    plan = "Blue Shield HMO/PPO"
    for fid in ORDER:
        for dtype, t in TYPES.items():
            if fid == 1:
                add(fid, plan, dtype, NOT_LISTED, tier="not available")
            elif fid == 2:
                add(fid, plan, dtype, KAISER_ONLY, tier="not available")
            else:
                hosp = HOSPITALS[fid]
                text = algorithm_text(fid, "blue shield%", "hmo/ppo")
                m = re.search(re.escape(t["label"]) + r":\s*(\d+)", text)
                check(m is not None, f"no '{t['label']}' in Blue Shield text at {hosp}")
                parsed = float(m.group(1))
                published = tic_rate(hosp, [t["drg"]])
                verification = (f"matches Blue Shield's published rate ({tic_month} file)" if parsed == published
                                else f"not yet verified (Blue Shield publishes {money(published)})")
                comp = tic_rate(hosp, COMPLICATED[dtype])
                median, band = drg_median(fid, "blue shield%", "hmo/ppo", t["drg"])
                add(fid, plan, dtype, f"Up to {money(parsed)}", ms_drg=t["drg"], amount=parsed,
                    amount_basis=f"case rate, MS-DRG {t['drg']}",
                    tier="1 (DRG case rate)" if parsed == published else "staging (not yet verified)",
                    rate_source="algorithm_text_parsed", verification=verification,
                    complications_amount=comp, median_paid=median, count_band=band,
                    complications_note=(f"With complications (MS-DRG {', '.join(COMPLICATED[dtype])}), "
                                        f"Blue Shield's published rate is {money(comp)}"))

    # ---- San Francisco Health Plan (Medi-Cal) ----
    plan = "San Francisco Health Plan (Medi-Cal)"
    pd_rows = con.sql(f"""
        SELECT negotiated_dollar, median_amount, count_band FROM charges
        WHERE file_id = 1 AND payer_name = '{SFHP_PAYER}' AND description = '{SFHP_PER_DIEM_ROW}'
          AND methodology = 'per diem'
    """).fetchall()
    check(len(pd_rows) == 1 and pd_rows[0][0] is not None, "expected one SF Health Plan L&D per diem at ZSFG")
    per_diem = float(pd_rows[0][0])
    pd_median = pd_rows[0][1] if pd_rows[0][1] is not None and pd_rows[0][2] in ("few", "many") else ""
    pd_band = pd_rows[0][2] or ""
    cpmc_text = algorithm_text(3, "%san francisco health plan%", "medi-cal")
    check("state specific Medicaid payment methodology" in cpmc_text,
          "CPMC SF Health Plan text no longer says 'state specific Medicaid payment methodology'")

    for fid in ORDER:
        for dtype, t in TYPES.items():
            if fid == 1:
                days = t["min_days"]
                total = round(per_diem * days, 2)
                add(fid, plan, dtype,
                    f"{money(per_diem)}/day; {money(total)} at the {days}-day minimum covered stay; "
                    f"each extra day +{money(per_diem)}",
                    amount=total, amount_basis=f"per diem x {days} days (federal minimum covered stay)",
                    tier="2 (per diem x days)", rate_source="negotiated_dollar",
                    verification="assumes the per diem covers the whole stay (file doesn't say)",
                    median_paid=pd_median, count_band=pd_band)
            elif fid == 3:
                add(fid, plan, dtype, STATE_METHOD, tier="not published")
            elif fid == 4:
                add(fid, plan, dtype, NOT_LISTED, tier="not available")
            else:
                add(fid, plan, dtype, KAISER_ONLY, tier="not available")

    # ---- Write outputs ----
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_CSV, "w", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)

    def cell(plan, fid, dtype):
        r = next(x for x in rows if x["plan"] == plan and x["file_id"] == fid and x["delivery_type"] == dtype)
        t = r["tier"]
        label = f"Tier {t.split()[0]}" if t[:1].isdigit() else t.capitalize()
        out = f"**{label}** · {r['display']}"
        if r["verification"]:
            out += f"<br>*{r['verification']}*"
        if r["median_paid"] != "":
            claims = "1–10 claims" if r["count_band"] == "few" else "11+ claims"
            out += f"<br>median paid {money(r['median_paid'])} ({r['count_band']}: {claims})"
        return out

    md = [
        "# Delivery cost comparison: first-pass prototype",
        "",
        f"Facility cost of the mother's hospital stay only (no newborn care, no physician fees). "
        f"Generated by `src/build_prototype.py` on {date.today().isoformat()}. "
        "Every choice behind these cells is logged in `docs/ASSUMPTIONS.md`.",
        "",
    ]
    for plan in ["Blue Shield HMO/PPO", "San Francisco Health Plan (Medi-Cal)"]:
        md += [f"## {plan}", "", "| Hospital | Vaginal delivery | C-section | File last updated |", "|---|---|---|---|"]
        for fid in ORDER:
            md.append(f"| {HOSPITALS[fid]} | {cell(plan, fid, 'vaginal')} | {cell(plan, fid, 'c-section')} | {updated[fid]} |")
        md.append("")
        if plan.startswith("Blue Shield"):
            md += ["- **Up to:** Sutter's contract pays the case rate or the hospital's billed charges, whichever is lower.",
                   "- **Complications can raise the price.** Blue Shield's own published rates:"]
            for r in rows:
                if r["plan"] == plan and r["complications_note"]:
                    md.append(f"  - {r['hospital']}, {r['delivery_type']}: {r['complications_note']}")
            md.append("- Deliveries with an added procedure (e.g. sterilization) may be priced differently and aren't shown.")
        else:
            md += ["- The per-day rate is ZSFG's published per diem for this plan. The totals use the federal minimum "
                   "covered stay (2 days vaginal, 4 days C-section), so they are a floor: a longer stay costs more."]
        md.append("")
    md += ["## How to read the tiers",
           "",
           "- **1 (DRG case rate):** a flat rate for the delivery, checked against the insurer's own published rate.",
           "- **2 (per diem x days):** a daily rate times a stated number of days.",
           "- **Not published:** the hospital lists the plan but publishes no delivery dollar amount for it.",
           "- **Not available:** the hospital's file doesn't list the plan.",
           ""]
    OUT_MD.write_text("\n".join(md))

    print(f"Wrote {len(rows)} rows to {OUT_CSV} and the table to {OUT_MD}\n")
    for r in rows:
        print(f"{r['plan'][:22]:22s} | {r['hospital']:13s} | {r['delivery_type']:9s} | {r['tier']:26s} | {r['display']}")


if __name__ == "__main__":
    main()
