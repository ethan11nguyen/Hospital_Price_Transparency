"""Pull Blue Shield of California TiC rates for Sutter delivery MS-DRGs from the AC-1 sample networks.

See docs/ASSUMPTIONS.md, "2026-11-08 — AC-1". The sample was fixed before any TiC rates were viewed.
Usage:  python src/tic_sutter_rates.py
Output: data/processed/tic_sutter_rates_2026-11-01.csv (one row per Sutter rate found)
"""
import csv
import gzip
import re
import time
import urllib.request
import zlib
from pathlib import Path

import duckdb
import ijson

INDEX = Path("data/raw/tic/2026-11-01_Blue-Shield-of-California_index.json.gz")
OUT = Path("data/processed/tic_sutter_rates_2026-11-01.csv")
SAMPLE = ["1251", "1013", "1120", "1116"]          # AC-1 v1 sample networks
SUTTER_NPIS = {"1740348929": "CPMC Van Ness", "1639523004": "Alta Bates"}
DRGS = {"768", "783", "784", "785", "786", "787", "788", "796", "797", "798", "805", "806", "807"}
FIELDS = ["hospital", "npi", "tin", "provider_group_id", "network_prefix", "network_name", "tic_file",
          "tic_last_updated_on", "billing_code_type", "billing_code_type_version", "billing_code", "name",
          "negotiation_arrangement", "negotiated_type", "negotiated_rate", "billing_class", "service_code",
          "billing_code_modifier", "expiration_date", "additional_information"]


def sample_files():
    """One file per sample network: the alphabetically first file name (logged choice)."""
    rows = duckdb.connect().sql(f"""
        SELECT DISTINCT unnest(r.in_network_files).location AS url
        FROM (SELECT unnest(reporting_structure) AS r
              FROM read_json('{INDEX}', maximum_object_size=400000000))
    """).fetchall()
    picks = {}
    for (url,) in rows:
        m = re.search(r"/(2026-11-01_(\d+)-[^/?]+\.json\.gz)", url)
        if m and m.group(2) in SAMPLE:
            name, prefix = m.group(1), m.group(2)
            if prefix not in picks or name < picks[prefix][0]:
                picks[prefix] = (name, url)
    return picks


def sutter_groups(url):
    """Read only the provider list. Return Sutter provider groups, the network name, and the file date."""
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    buf = ""
    with urllib.request.urlopen(url, timeout=120) as resp:
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            buf += d.decompress(chunk).decode("utf-8", "ignore")
            i = buf.find('"in_network"')
            if i != -1:
                buf = buf[:i]
                break
    if re.search(r'"provider_references"\s*:\s*\[\s*\{\s*"location"', buf):
        print("   WARNING: provider list is stored in separate files; this script won't see it")
    updated = re.search(r'"last_updated_on"\s*:\s*"([^"]*)"', buf)
    groups, network = {}, None
    for e in re.split(r'(?=\{\s*"provider_group_id")', buf)[1:]:
        gid = re.search(r'"provider_group_id"\s*:\s*"?([\w.-]+)', e).group(1)
        nm = re.search(r'"network_name"\s*:\s*\[\s*"([^"]*)"', e)
        if nm and network is None:
            network = nm.group(1)
        for npi, hosp in SUTTER_NPIS.items():
            if re.search(r"\b" + npi + r"\b", e):
                tin = re.search(r'\{\s*"npi"\s*:\s*\[[^\]]*\b' + npi + r'\b[^\]]*\]\s*,\s*"tin"\s*:\s*\{[^}]*"value"\s*:\s*"([^"]*)"', e)
                groups.setdefault(gid, []).append((hosp, npi, tin.group(1) if tin else ""))
    return groups, network or "", updated.group(1) if updated else ""


class Counting:
    """Wraps the download so we can report how many MB have streamed through."""
    def __init__(self, f):
        self.f, self.n = f, 0

    def read(self, size=-1):
        b = self.f.read(size)
        self.n += len(b)
        return b


def sutter_rates(url, groups, base):
    """Stream the rates section; yield one row per Sutter rate on a delivery MS-DRG."""
    t0, seen = time.time(), 0
    with urllib.request.urlopen(url, timeout=120) as resp:
        raw = Counting(resp)
        for item in ijson.items(gzip.GzipFile(fileobj=raw), "in_network.item", use_float=True):
            seen += 1
            if seen % 200000 == 0:
                print(f"   ...{seen:,} codes scanned, {raw.n/1e9:.2f} GB downloaded, {time.time()-t0:.0f}s")
            ctype = str(item.get("billing_code_type", ""))
            code = str(item.get("billing_code", "")).lstrip("0")
            if "DRG" not in ctype.upper() or code not in DRGS:
                continue
            for nr in item.get("negotiated_rates", []):
                hits = [h for ref in nr.get("provider_references", []) for h in groups.get(str(ref), [])]
                for pg in nr.get("provider_groups", []):                       # providers listed inline
                    for npi in pg.get("npi", []):
                        if str(npi) in SUTTER_NPIS:
                            hits.append((SUTTER_NPIS[str(npi)], str(npi), str(pg.get("tin", {}).get("value", ""))))
                for hosp, npi, tin in hits:
                    gid = ",".join(str(r) for r in nr.get("provider_references", [])) or "inline"
                    for p in nr.get("negotiated_prices", []):
                        yield {**base, "hospital": hosp, "npi": npi, "tin": tin, "provider_group_id": gid,
                               "billing_code_type": ctype,
                               "billing_code_type_version": item.get("billing_code_type_version", ""),
                               "billing_code": item.get("billing_code", ""), "name": item.get("name", ""),
                               "negotiation_arrangement": item.get("negotiation_arrangement", ""),
                               "negotiated_type": p.get("negotiated_type", ""),
                               "negotiated_rate": p.get("negotiated_rate", ""),
                               "billing_class": p.get("billing_class", ""),
                               "service_code": "|".join(map(str, p.get("service_code", []) or [])),
                               "billing_code_modifier": "|".join(map(str, p.get("billing_code_modifier", []) or [])),
                               "expiration_date": p.get("expiration_date", ""),
                               "additional_information": p.get("additional_information", "")}
    print(f"   done: {seen:,} codes scanned, {raw.n/1e9:.2f} GB, {time.time()-t0:.0f}s")


def main():
    print("ijson backend:", ijson.backend, "(yajl2_c is fast; 'python' will be much slower)")
    picks = sample_files()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="") as f:
        csv.DictWriter(f, FIELDS).writeheader()
    for prefix in SAMPLE:
        if prefix not in picks:
            print(f"\n=== {prefix}: no file in the index")
            continue
        name, url = picks[prefix]
        print(f"\n=== {prefix}: {name}")
        try:
            groups, network, updated = sutter_groups(url)
            print(f"   network: {network} | file date: {updated} | Sutter provider groups: {groups or 'none'}")
            if not groups:
                continue
            base = {"network_prefix": prefix, "network_name": network, "tic_file": name, "tic_last_updated_on": updated}
            n = 0
            with open(OUT, "a", newline="") as f:
                w = csv.DictWriter(f, FIELDS)
                for row in sutter_rates(url, groups, base):
                    w.writerow(row)
                    n += 1
                    f.flush()
            print(f"   Sutter delivery rates found: {n}")
        except Exception as e:
            print(f"   ERROR on {prefix}: {type(e).__name__}: {e}  (moving to the next network)")

    print("\n=== Summary: hospital x DRG x network")
    duckdb.sql(f"""
        SELECT hospital, billing_code AS drg, network_prefix AS net,
               string_agg(DISTINCT negotiated_type || ' ' || negotiated_rate, '; ') AS rates
        FROM read_csv('{OUT}', all_varchar=true)
        GROUP BY ALL ORDER BY hospital, drg, net
    """).show(max_rows=200, max_width=200)


if __name__ == "__main__":
    main()
