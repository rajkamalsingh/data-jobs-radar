#!/usr/bin/env python3
"""Find more companies to scan.

  python3 discover.py

0. Hacker News "Who is hiring?" threads from the past year: collects the job board links startups posted.
1. Y Combinator startups that say they are hiring: looks for each one's public job board.
2. The company, university and research sites in candidates.txt: keeps the ones that answer.
3. boards_to_try.csv, about 11,000 company boards on Greenhouse, Lever and Ashby, many of them startups:
   keeps the ones that are hiring for a data role in the US (or with no country given) or a lab or neuroscience role anywhere right now.
   To run only this part: python3 discover.py --boards. You can stop it any time and it carries on from there.

Only boards that really have jobs are added to companies.csv. Run it once a month to pick up new startups.
"""
import csv, json, re, sys, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor

import scan, science

YC = "https://yc-oss.github.io/api/companies/hiring.json"


def guesses(company):
    name = company["name"].lower()
    host = urllib.parse.urlparse(company.get("website") or "").hostname or ""
    host = re.sub(r"^www\.", "", host)
    out = [re.sub(r"[^a-z0-9]", "", name), re.sub(r"[^a-z0-9]+", "-", name).strip("-"), host.split(".")[0], host]
    return [g for g in dict.fromkeys(out) if len(g) > 2]


def mentions(company, texts):
    """The board must name this company, so we don't pick up a different one with the same short name."""
    host = re.sub(r"^www\.", "", urllib.parse.urlparse(company.get("website") or "").hostname or "~none~")
    name = re.compile(r"(?<!\w)%s(?!\w)" % re.escape(company["name"]), re.I)
    distinctive = len(re.sub(r"\W", "", company["name"])) >= 5
    return any(host in t.lower() or (distinctive and name.search(t)) for t in texts)


def startup(company):
    for slug in guesses(company):
        q = urllib.parse.quote(slug)
        for platform, url in (("ashby", f"https://api.ashbyhq.com/posting-api/job-board/{q}"),
                              ("greenhouse", f"https://boards-api.greenhouse.io/v1/boards/{q}/jobs?content=true"),
                              ("lever", f"https://api.lever.co/v0/postings/{q}?mode=json&limit=5")):
            if (platform, slug) in HAVE: return None
            try:
                d = scan.get(url)
            except Exception:
                continue
            jobs = d if isinstance(d, list) else d.get("jobs") or []
            texts = [str(j.get("company_name") or "") + " " + scan.plain(j.get("descriptionPlain") or j.get("content") or "") for j in jobs[:5]]
            if jobs and mentions(company, texts):
                return platform, slug, company["name"], "startup"
    return None


def hacker_news():
    """Board links from the last 12 monthly threads, as {(platform, slug): company}."""
    api, out = "https://hn.algolia.com/api/v1", {}
    try:
        hits = scan.get(f"{api}/search_by_date?query=hiring&tags=story,author_whoishiring&hitsPerPage=40")["hits"]
    except Exception as e:
        print("Could not load Hacker News:", e)
        return out
    for t in [h for h in hits if "who is hiring" in h["title"].lower()][:12]:
        try:
            posts = scan.get(f"{api}/items/{t['objectID']}").get("children") or []
        except Exception:
            continue
        for c in posts:
            head = (scan.lines(c.get("text")) or [""])[0]
            company = re.sub(r"\s*[(\[].*?[)\]]|https?://\S+", "", head.split("|")[0]).strip(" ,:-")
            if "|" not in head or not 0 < len(company) <= 60: continue
            for u in scan.links(c.get("text")):
                hit = scan.parse_link(u)
                if hit and hit[0] != "smartrecruiters" and (hit[0], hit[1].lower()) not in HAVE: out.setdefault((hit[0], hit[1].lower()), (*hit, company, "startup"))
    return out


def alive(row):
    """Keep a board only if it answers and has at least one job."""
    try:
        return row if next(iter(scan.PLATFORMS[row[0]](row[1])), None) else None
    except Exception:
        return None


def campus(line):
    url, _, name = line.partition(" ")
    hit = scan.parse_link(url)
    if not hit or (hit[0], hit[1].lower()) in HAVE: return None
    return alive((*hit, name.strip(), scan.sector(name)))


def board_name(platform, slug):
    if platform == "greenhouse":
        try:
            return scan.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}")["name"].strip()
        except Exception:
            pass
    name = re.sub(r"[-_ ]+(inc|careers|jobs|hq)$", "", slug, flags=re.I)
    name = re.sub(r"[-_]+", " ", name).strip()
    return name.title() if name.islower() else name


def add_rows(rows):
    with open(scan.ROOT / "companies.csv", "a", newline="", encoding="utf-8") as f: csv.writer(f).writerows(rows)


def sweep():
    """Try every board in boards_to_try.csv, and keep those with a data role in the US or with no country given."""
    path, memo = scan.ROOT / "boards_to_try.csv", scan.SITE / "boards_tried.json"
    if not path.exists(): return
    tried = json.loads(memo.read_text()) if memo.exists() else {}
    with open(path, newline="", encoding="utf-8") as f:
        todo = [r for r in csv.DictReader(f) if (r["platform"], r["slug"].lower()) not in HAVE and (time.time() - tried.get(f"{r['platform']}:{r['slug']}", 0) > 25 * 86400
                or science.EMPLOYER.search(r["slug"]) and f"lab:{r['platform']}:{r['slug']}" not in tried)]
    if not todo: return print("Every board in boards_to_try.csv was tried in the last 25 days.")
    print(f"Trying {len(todo)} more company boards. You can stop with Ctrl+C and run it again later.", flush=True)
    memo.parent.mkdir(exist_ok=True)
    kept = done = 0
    for at in range(0, len(todo), 400):
        rows = []
        for b, found, err in scan.Lanes().map(scan.scan_board, todo[at:at + 400]):
            if err and err != "HTTP 404": continue                  # try again next time
            tried[f"{b['platform']}:{b['slug']}"] = int(time.time())
            if science.EMPLOYER.search(b["slug"]): tried[f"lab:{b['platform']}:{b['slug']}"] = int(time.time())
            if any(f["role"] and scan.region(f["loc"]) != "other" or f["lab"] for f in found):
                name = board_name(b["platform"], b["slug"])
                rows.append((b["platform"], b["slug"], name, scan.sector(name)))
        add_rows(rows)
        memo.write_text(json.dumps(tried))
        kept += len(rows); done += len(todo[at:at + 400])
        print(f"  {done} of {len(todo)} tried, {kept} kept", flush=True)
    print(f"Added {kept} companies that are hiring for data or lab roles. Now run scan.py.")


def load_have():
    """Fill HAVE with the boards already on the list. Returns the company names in a comparable form."""
    names = set()
    for name in ("companies.csv", "companies_extra.csv"):
        if not (scan.ROOT / name).exists(): continue
        with open(scan.ROOT / name, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                HAVE.add((r["platform"], r["slug"].lower()))
                names.add(scan.norm(r["company"]))
    return names


def main():
    load_have()
    if "--boards" in sys.argv: return sweep()
    lines = [l.strip() for l in (scan.ROOT / "candidates.txt").read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    try:
        companies = scan.get(YC)
    except Exception as e:
        companies = []
        print("Could not load the Y Combinator list:", e)
    found = hacker_news()
    print(f"Checking {len(found)} boards from Hacker News, {len(lines)} sites from candidates.txt, and {len(companies)} startups. This takes several minutes.", flush=True)
    with ThreadPoolExecutor(16) as pool:
        schools = [x for x in pool.map(campus, lines) if x]
        hn = [x for x in pool.map(alive, found.values()) if x]
        HAVE.update((x[0], x[1].lower()) for x in hn)
        startups = [x for x in pool.map(startup, companies) if x]
    new = list({(x[0], x[1].lower()): x for x in hn + schools + startups}.values())
    add_rows(new)
    HAVE.update((x[0], x[1].lower()) for x in new)
    if schools: print("From candidates.txt:", ", ".join(x[2] for x in schools))
    print(f"Added {len(schools)} sites from candidates.txt, {len(startups)} Y Combinator startups and {len(hn)} from Hacker News.")
    sweep()


HAVE = set()
if __name__ == "__main__":
    main()