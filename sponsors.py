#!/usr/bin/env python3
"""Count each employer's H-1B filings from the US Labor Department's public files.

  1. Download the LCA_Disclosure_Data files in your browser from
     https://www.dol.gov/agencies/eta/foreign-labor/performance
  2. Put them in the folder called gov, next to this file.
  3. python3 sponsors.py        writes sponsors.csv, which scan_old.py reads

Needs Python 3.9+ and nothing else. Each file takes a minute or more to read.
"""
import csv, re, sys, zipfile
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree.ElementTree import iterparse

ROOT = Path(__file__).resolve().parent
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
SUFFIX = re.compile(r"\b(incorporated|inc|llc|l l c|corporation|corp|limited|ltd|company|co|lp|llp|l p|plc|pbc|na|n a|usa|us|u s|the|holdings?|group|gmbh|ag|sa)\b")
DATA_JOB = re.compile(r"\bdata\b|analytic|analyst|machine learning|\b(ai|ml|bi)\b|business intelligence|statistic|scientist", re.I)


def norm(name):
    s = re.sub(r"[^a-z0-9]+", " ", (name or "").lower().replace("&", " and ").replace("'", "")).strip()
    return " ".join(SUFFIX.sub(" ", s).split()) or s


def rows(path):
    """Yield each row of the first sheet as {column letters: text}, reading as a stream."""
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            with z.open("xl/sharedStrings.xml") as f:
                it = iterparse(f, events=("start", "end"))
                root = next(it)[1]
                for ev, e in it:
                    if ev == "end" and e.tag == NS + "si":
                        shared.append("".join(t.text or "" for t in e.iter(NS + "t")))
                        root.clear()
        sheet = min((n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n)), key=lambda n: int(re.search(r"\d+", n)[0]))
        with z.open(sheet) as f:
            data = None
            for ev, e in iterparse(f, events=("start", "end")):
                if ev == "start":
                    if e.tag == NS + "sheetData": data = e
                    continue
                if e.tag != NS + "row": continue
                out = {}
                for i, c in enumerate(e.findall(NS + "c")):
                    col = re.sub(r"\d", "", c.get("r") or "") or i
                    if c.get("t") == "inlineStr":
                        out[col] = "".join(t.text or "" for t in c.iter(NS + "t"))
                    else:
                        v = c.find(NS + "v")
                        if v is not None and v.text is not None:
                            out[col] = shared[int(v.text)] if c.get("t") == "s" else v.text
                yield out
                data.clear()


def main():
    files = sorted((ROOT / "gov").glob("*.xlsx"))
    files = [f for f in files if not f.name.startswith("~")]
    if not files:
        (ROOT / "gov").mkdir(exist_ok=True)
        sys.exit("No files found. Download the LCA_Disclosure_Data files from\nhttps://www.dol.gov/agencies/eta/foreign-labor/performance\nand put them in the gov folder, then run this again.")
    seen, total, data, names, years = set(), Counter(), Counter(), defaultdict(Counter), set()
    for path in files:
        print("Reading", path.name, flush=True)
        it, n = rows(path), 0
        col = {str(v).strip().upper(): k for k, v in next(it, {}).items()}
        need = ["CASE_NUMBER", "CASE_STATUS", "VISA_CLASS", "JOB_TITLE", "EMPLOYER_NAME"]
        if any(c not in col for c in need):
            print("  Skipped: this isn't a main LCA disclosure file (missing", ", ".join(c for c in need if c not in col) + ")")
            continue
        trade = col.get("TRADE_NAME_DBA")
        m = re.search(r"FY(20\d\d)", path.name, re.I)
        if m: years.add(m[1])
        for r in it:
            case = r.get(col["CASE_NUMBER"])
            if not case or case in seen or r.get(col["VISA_CLASS"], "").strip().upper() != "H-1B" or r.get(col["CASE_STATUS"], "").strip().lower() != "certified": continue
            seen.add(case); n += 1
            legal = r.get(col["EMPLOYER_NAME"], "").strip()
            isdata = bool(DATA_JOB.search(r.get(col["JOB_TITLE"], "")))
            for k in {norm(legal), norm(r.get(trade, "")) if trade else ""} - {""}:
                total[k] += 1; data[k] += isdata; names[k][legal] += 1
        print(f"  {n:,} certified H-1B filings")
    if not total: sys.exit("Nothing usable was found, so sponsors.csv was not changed.")
    label = "FY" + "-".join(sorted({min(years), max(years)})) if years else "files provided"
    with open(ROOT / "sponsors.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["key", "legal_name", "filings", "data_filings", "period"])
        for k, n in total.most_common(): w.writerow([k, names[k].most_common(1)[0][0], n, data[k], label])
    print(f"Saved {len(total):,} employers to sponsors.csv. Now run scan_old.py.")


if __name__ == "__main__":
    main()
