#!/usr/bin/env python3
"""Find startups that raised money recently, from the SEC's public Form D files.

US companies that sell shares privately (pre-seed, seed, Series A and so on) usually report it to the SEC on Form D.

  1. In your browser, download the latest 4 to 8 files (2026 Q3, 2026 Q2 and so on) from
     https://www.sec.gov/data-research/sec-markets-data/form-d-data-sets
  2. Put the zip files in the folder called gov, next to this file. Don't unzip them.
  3. python3 funding.py          writes funding.csv, then looks for each company's public job board
     python3 funding.py --list   only writes funding.csv

You can stop it any time with Ctrl+C and run it again later: it carries on from there.
Run it again every three months, when the SEC adds a new file.
"""
import csv, io, json, re, sys, time, zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import discover, scan_old
from sponsors import norm

NOT_STARTUPS = re.compile(r"fund|real estate|reit|oil|gas|coal|invest|commercial|residential|construction|restaurant|lodging|tourism|airline|agricultur|commercial banking", re.I)
VEHICLE = re.compile(r"\b(fund|spv|l\.?p\.?|partners|partnership|trust|properties|realty|acquisition|ventures? [ivx\d]+|series [a-z\d]+|co-?invest\w*|holdco|capital|reit|opco|llp|dst|syndicate)\b", re.I)
LEGAL = re.compile(r"[,\s]+(incorporated|inc|llc|l\.l\.c|corporation|corp|ltd|limited|co|pbc|public benefit corporation|company)\.?$", re.I)
LOW, HIGH = 250_000, 250_000_000


def table(z, name):
    inner = next((n for n in z.namelist() if n.upper().endswith((name + ".TSV", name + ".TXT"))), None)
    if not inner: raise ValueError(f"{name} is missing from the file")
    with z.open(inner) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8", errors="replace", newline=""), delimiter="\t", quoting=csv.QUOTE_NONE)


def filed(text):
    for form in ("%d-%b-%y", "%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime((text or "").strip().title(), form).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return ""


def clean(name):
    name = " ".join((name or "").split())
    for _ in range(2): name = LEGAL.sub("", name).strip(" ,.")
    return name.title() if name.isupper() and len(name) > 4 else name


def read(files):
    """{name key: row} with each company's latest raise. Names used by two different companies are left out."""
    out, owners = {}, {}
    for path in files:
        with zipfile.ZipFile(path) as z:
            when = {r["ACCESSIONNUMBER"]: filed(r["FILING_DATE"]) for r in table(z, "FORMDSUBMISSION")}
            money = {}
            for r in table(z, "OFFERING"):
                try:
                    sold = float(r["TOTALAMOUNTSOLD"] or 0)
                except ValueError:
                    continue
                if LOW <= sold <= HIGH and not NOT_STARTUPS.search(r["INDUSTRYGROUPTYPE"] or ""): money[r["ACCESSIONNUMBER"]] = (sold, r["INDUSTRYGROUPTYPE"])
            n = 0
            for r in table(z, "ISSUERS"):
                a, name = r["ACCESSIONNUMBER"], clean(r["ENTITYNAME"])
                if a not in money or r["IS_PRIMARYISSUER_FLAG"].strip().upper() not in ("YES", "Y", "TRUE", "1") or VEHICLE.search(r["ENTITYNAME"] or "") or len(name) < 3: continue
                key, n = norm(name), n + 1
                owners.setdefault(key, set()).add(r["CIK"].lstrip("0"))
                if key not in out or when.get(a, "") > out[key]["date"]:
                    out[key] = dict(key=key, company=name, amount=int(money[a][0]), date=when.get(a, ""), industry=money[a][1], founded=(r.get("YEAROFINC_VALUE_ENTERED") or "").strip())
        print(f"{path.name}: {n} companies that raised money", flush=True)
    return {k: v for k, v in out.items() if len(owners[k]) == 1}


def find_boards(rows):
    memo = scan_old.SITE / "funded_tried.json"
    tried = json.loads(memo.read_text()) if memo.exists() else {}
    known = discover.load_have()
    todo = [r for r in sorted(rows.values(), key=lambda r: r["date"], reverse=True) if r["key"] not in known and time.time() - tried.get(r["key"], 0) > 80 * 86400]
    print(f"Looking for the job boards of {len(todo)} funded companies, newest raises first. You can stop with Ctrl+C and run it again later.", flush=True)
    memo.parent.mkdir(exist_ok=True)
    kept = 0
    for at in range(0, len(todo), 200):
        part = todo[at:at + 200]
        with ThreadPoolExecutor(16) as pool:
            hits = [x for x in pool.map(discover.startup, [dict(name=r["company"]) for r in part]) if x]
        hits = [x for x in hits if (x[0], x[1].lower()) not in discover.HAVE]
        discover.HAVE.update((x[0], x[1].lower()) for x in hits)
        discover.add_rows(hits)
        tried.update((r["key"], int(time.time())) for r in part)
        memo.write_text(json.dumps(tried))
        kept += len(hits)
        print(f"  {at + len(part)} of {len(todo)} checked, {kept} job boards found", flush=True)
    print(f"Added {kept} funded startups. Now run scan.py.")


def main():
    folder = scan_old.ROOT / "gov"
    folder.mkdir(exist_ok=True)
    files = sorted((f for f in folder.iterdir() if re.match(r"20\d\d_?q[1-4].*\.zip$", f.name, re.I)), key=lambda f: f.name.lower())
    if not files:
        sys.exit("No Form D files found. Download the latest 4 to 8 zip files from\nhttps://www.sec.gov/data-research/sec-markets-data/form-d-data-sets\nand put them in the gov folder without unzipping them, then run this again.")
    rows = read(files)
    with open(scan_old.ROOT / "funding.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["key", "company", "amount", "date", "industry", "founded"])
        w.writeheader()
        w.writerows(sorted(rows.values(), key=lambda r: r["date"], reverse=True))
    print(f"funding.csv lists {len(rows)} companies.")
    if "--list" not in sys.argv: find_boards(rows)


if __name__ == "__main__":
    main()