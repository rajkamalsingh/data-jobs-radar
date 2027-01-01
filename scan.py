#!/usr/bin/env python3
"""Data Jobs Radar: read company job boards directly, keep data roles, newest first.

  python3 scan.py            scan everything, write site/
  python3 scan.py --test     scan 5 companies per platform and print what happened
  python3 scan.py --test jobvite oracle      the same, for the systems you name
  python3 scan.py --add URL "Company Name"   add a company from its careers link

Needs Python 3.9+ and nothing else.
"""
import http.client
import csv, gzip, html, json, os, re, shutil, sys, threading, time, urllib.error, urllib.parse, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import science
from sponsors import norm

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
STATE = SITE / "state.json"
HOUR, DAY = 3600, 86400
RULES = 5  # raise this when the matching rules change, so old jobs are not announced as new

# ---------- which titles count as data jobs (first match wins) ----------
ROLES = [
    ("Analytics Engineer", r"\banalytics engineer"),
    ("ML / AI", r"\b(machine learning|deep learning|ml ?ops|(ai|ml|ai/ml|ml/ai|genai|llm|nlp|computer vision) (engineer|scientist|researcher|developer|architect)|applied (ai|ml|scientist)|(ai|ml) (software|research|platform|infrastructure|data|solutions? architect)|prompt engineer|(search relevance|recommend(er|ation)s?( systems?)?|knowledge graph) engineer)\b|\bengineer.*\b(ml|machine learning)\b|\btechnical staff\b.*\b(ml|ai|machine learning|data)\b"),
    ("Data Scientist", r"\b(data scien(ce|tist)s?|(decision|modell?ing|marketing|measurement) scien(ce|tist)|(research |staff |senior |principal |lead )?scientist\b.*\b(data|personali[sz]ation|ads|growth|experimentation|causal|forecasting)|quant(itative)? (analyst|developer|model(l)?er|researcher|research|strategist)|(bio)?statistician|(statistical|sas|r) programmer|econometrician|(credit |fraud )?risk model(l)?(er|ing))\b"),
    ("Data Engineer", r"\b(data (software |platform |infrastructure |integration |pipeline |warehouse |ops |operations )?(engineer(ing)?|developer)s?|big data|etl|elt|data ?warehous(e|ing)|dataops|(databricks|snowflake|spark|dbt) (engineer|developer))\b|\bengineer(ing)?\W+data\b|\bdata ?[/&] ?ai engineer|\bengineer.*\bdata (platform|infrastructure|engineering|pipelines?)\b"),
    ("BI", r"\b(business intelligence|bi (analyst|developer|engineer|architect|manager|lead)|power ?bi|tableau|looker|data visuali[sz]ation|sql (developer|programmer)|report(ing|s)? (developer|writer|engineer))\b"),
    ("Data Platform & Governance", r"\bdata (architect(ure)?|governance|quality|steward(ship)?|model(l)?er|modeling|management|strateg(y|ist)|products? (manager|owner|lead)|catalog|conversion|migration|operations (lead|manager)|lead|leader|officer)\b|\b(head|director|vp|vice president|chief|manager)\b(,| of|,? the)? (enterprise )?data\b(?! (cent|entry))|\bmaster data\b|\bdatabase (administrator|engineer|developer|architect|manager|analyst)\b|\bproduct manager.*\bdata\b"),
    ("Data Analyst", r"\b(data (\w+ )?(analyst|analytics|analysis|specialist)s?|(product|marketing|business|people|growth|risk|fraud|customer|web|digital|sales|revenue|healthcare|operations|clinical|financial|supply chain|commercial|hr|workforce|decision|reporting|insights?|strategy|pricing|credit|quantitative) (data |insights? )?analytics|analytics (\w+ )?(analyst|manager|lead|associate|specialist|consultant|director)|(analyst|manager|lead|director|associate|specialist)\b.*\banalytics|(product|reporting|insights?|analytics|bi|sql) analyst|analytics$)\b|\bdata\b.*\b(analyst|consultant)\b|\banalyst\b.*\bdata\b"),
]
ROLES = [(n, re.compile(p, re.I)) for n, p in ROLES]
NOT_DATA = re.compile(
    r"\bdata[ -]?cent(er|re)s?\b|\bdatacent(er|re)|\bdata entry\b|\bdata cabl|\baccount (executive|manager|director)|\bsales (engineer|executive|development|representative|manager|director)"
    r"|\bcounsel\b|\battorney\b|\bparalegal\b|\bsolutions? (engineer|consultant)(?!.*\b(data|ai|analytics)\b)|\bdata (privacy|protection|collector|collection|annotat|label)|\bAI (tutor|trainer)|\brecruiter\b|\bphlebotom|\bnurse\b|\btechnician\b", re.I)


def classify(title):
    if NOT_DATA.search(title):
        return None
    return next((name for name, rx in ROLES if rx.search(title)), None)


# ---------- wider roles: kept only when the description shows real data work ----------
WIDER = [
    ("Forward Deployed Engineer", r"\bforward[ -]deployed\b|\bfde\b", 2),
    ("Project / Program Manager", r"\b(project|program(me)?|delivery|portfolio) (manager|management|lead|director|coordinator|specialist|officer|analyst)\b|\b(tpm|scrum master|pmo|product owner|agile coach|release manager|engagement (manager|lead)|(process|continuous) improvement (manager|lead|specialist))\b", 2),
    ("Researcher", r"\b(researcher|research (\w+ )?(scientist|analyst|associate|engineer|manager|lead|director|fellow|coordinator|specialist)|economist|epidemiologist|bioinformati\w+|computational (biologist|scientist|chemist)|(staff|senior|principal|lead) scientist|scientist (i|ii|iii|iv)|postdoc\w*)\b", 2),
    ("Analyst", r"\banalysts?\b|\b(data|reporting|insights?|gis|geospatial|evaluation|measurement|forecasting|metrics|informatics|performance|experimentation|business intelligence) (\w+ )?(specialist|associate|coordinator|lead|manager|partner|administrator)\b"
                r"|\bactuar(y|ial)\b|\bdemand planner\b|\binformaticist\b|\bmodel (validation|risk)\b|\bontologist\b|\bknowledge engineer\b|\boptimi[sz]ation (engineer|scientist)\b|\b(associate|specialist|lead|partner)\b.{0,4}\b(data|insights)\b"
                r"|\b((business|revenue|product|marketing|sales|people) operations|strategy (&|and) operations|bizops|revops) (\w+ )?(associate|specialist|lead|partner)\b", 2),
    ("Consultant / Architect", r"\bconsultants?\b|\b(solutions?|enterprise|cloud|technical|information|systems|ai) architect\b|\bai (strategist|specialist|lead)\b|\bdeployment strategist\b|\bsolutions? engineer\b.*\b(data|ai|analytics)\b", 3),
    ("Manager, data-heavy", r"\b(product|operations|strategy|engineering|technical|technology|insights?|research|risk|business|transformation|reporting|platform|systems|implementation|innovation|digital|growth|ai|it|information|forecasting|intelligence)\b.{0,25}\b(manager|director|head|lead|vp)\b|\b(manager|director|head|lead|vp|vice president)\b.{0,12}\b(product|operations|strategy|engineering|technology|insights?|research|risk|transformation|reporting|platform|systems|digital|growth|ai)\b|\bchief of staff\b", 3),
]
WIDER = [(n, re.compile(p, re.I), k) for n, p, k in WIDER]
DATA_WORK = [re.compile(p, re.I) for p in (
    r"\bsql\b", r"\bpython\b|\bpandas\b", r"\bdata (analysis|analytics|analyst)|\banaly[sz](e|es|ing) (\w+ ){0,3}data\b", r"\bdata (pipelines?|engineer\w*|platforms?|infrastructure|warehous\w+|lakes?|lakehouse|models?|modell?ing|integration|migration)\b",
    r"\bdashboards?\b|\bdata visuali[sz]ation", r"\btableau\b|\bpower ?bi\b|\blooker\b|\bqlik\w*", r"\bmachine learning\b|\bdata scien(ce|tists?)\b|\bpredictive model", r"\bsnowflake\b|\bdatabricks\b|\bbigquery\b|\bredshift\b|\bspark\b|\bairflow\b|\bdbt\b",
    r"\bstatistic(s|al)\b|\bexperimentation\b|\ba/b test", r"\bdata (governance|quality|strategy|products?|management)\b|\bmaster data\b", r"\bbusiness intelligence\b|\betl\b|\belt\b", r"\blarge (data ?sets?|language models?)\b|\bllms?\b")]


def wider(title):
    """(role, how many kinds of data work the description must mention) or None"""
    if NOT_DATA.search(title): return None
    return next(((name, need) for name, rx, need in WIDER if rx.search(title)), None)


def data_kinds(text):
    return sum(1 for rx in DATA_WORK if rx.search(text))


# ---------- what the posting says about visas ----------
VISA = r"(sponsor(ship|ed|ing)?|h-?1b)"
SAYS_NO = re.compile(
    r"\b(not|unable|cannot|can't|won't|don't|doesn't|aren't|isn't|never)\b[^.!?;]{0,90}\b(sponsor(ship|ed|ing)?\b[^.!?;]{0,50}\b(visas?|work|employment|immigration|h-?1b|authori[sz]ation|candidates?|applicants?)|(visas?|immigration|employment|work authori[sz]ation|h-?1b)[ -](\w+ ){0,2}sponsor)"
    r"|\bno\b (\w+ ){0,3}(visa|immigration|employment|h-?1b) sponsor"
    r"|\b(visa|immigration|employment|h-?1b) sponsorship\b[^.!?;]{0,40}\b(not|unavailable)\b"
    r"|\bsponsorship\b[^.!?;]{0,25}\b(is|are|will be) (not|unavailable)\b"
    r"|\bwithout\b[^.!?;]{0,70}\bsponsor(ship)?\b", re.I)
SAYS_YES = re.compile(
    r"\b(we|company|will|do|can|may|happy to|able to|willing to) (also )?(sponsor|provide|offer|support)s? (\w+[ -]){0,3}(visas?|immigration|h-?1b)\b"
    r"|(?<!no )\b(visa|h-?1b|immigration) sponsorship\b[^.!?;]{0,25}\b(is|are|may be|can be)? ?(available|offered|provided|considered)\b"
    r"|(?<!not )\b(eligible|open) (for|to) (visa|h-?1b|immigration) sponsorship", re.I)
CITIZEN = re.compile(
    r"\bmust be (a |an )?(u\.?s\.?|united states) citizens?\b(?![^.;]{0,40}\bor\b)|\b(u\.?s\.?|united states) citizenship (is |status )?(required|mandatory)|\b(requires?|required:?) (u\.?s\.?|united states) citizenship"
    r"|\b(active|current|obtain|hold|possess|maintain)\b[^.;]{0,40}\b(security|secret|ts/sci|top secret)\b[^.;]{0,12}clearance|\bsecurity clearance (is )?required", re.I)


def visa_says(text):
    """'citizen', 'no', 'yes', or 'silent' when the posting does not mention it."""
    text = text.replace("\u2019", "'")
    if CITIZEN.search(text): return "citizen"
    no = SAYS_NO.search(text)
    # "We do sponsor visas! However, we can't for every role" is still a yes.
    yes = SAYS_YES.search(text)
    if yes and not (no and no.start() <= yes.start() < no.end()): return "yes"
    return "no" if no else "silent"


def plain(markup):
    text = html.unescape(html.unescape(markup or ""))
    text = re.sub(r"</(p|li|h\d|div)>|<br\s*/?>", ". ", text)
    return " ".join(re.sub(r"<[^>]+>", " ", text).split())


def level(title):
    t = title.lower()
    if re.search(r"\b(director|head|vp|vice president|chief|manager|mgr)\b", t): return "Manager+"
    if re.search(r"\b(senior|sr|staff|principal|lead|distinguished|iii|iv|v)\b", t): return "Senior+"
    if re.search(r"\b(junior|jr|entry|new grad|graduate|associate|early career|university|i)\b", t): return "Entry"
    return "Mid / unstated"


# ---------- location ----------
STATES = "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split()
STATE_NAMES = "alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|west virginia|wisconsin|wyoming"
US_CITY = "san francisco|sf|nyc|bay area|los angeles|chicago|boston|seattle|austin|atlanta|denver|dallas|houston|miami|philadelphia|phoenix|san diego|san jose|palo alto|mountain view|menlo park|sunnyvale|santa clara|santa monica|brooklyn|portland|detroit|minneapolis|nashville|salt lake city|charlotte|pittsburgh|raleigh|plano|bellevue|redmond"
CLEAR_CODE = re.compile(r"(?:,\s*|\s(?=[A-Z]{2}(?:$|\s*[,(])))(AK|CT|FL|HI|IA|KS|MI|ND|NH|NJ|NM|NV|NY|OH|OK|OR|RI|TX|UT|VT|WA|WI|WV|WY|DC)\b")  # states whose code is not also a country
US_WORD = re.compile(r"\b(united states|usa|u\.s\.a?|%s|%s)(?!\w)|\bamericas\b" % (STATE_NAMES, US_CITY), re.I)
US_CODE = re.compile(r"(?:^|[\s,(/|;-])(US|%s)(?=$|[\s,)/|;-])" % "|".join(STATES))
# Two-letter codes that are also countries or provinces are resolved by this list first.
ELSEWHERE = re.compile(r"\b(canada|india|united kingdom|uk|england|scotland|ireland|germany|france|spain|portugal|italy|poland|romania|netherlands|belgium|sweden|norway|denmark|finland|switzerland|austria|czech\w*|hungary|greece|turkey|ukraine|serbia|bulgaria|croatia|lithuania|estonia|latvia|israel|egypt|south africa|nigeria|kenya|uae|emirates|dubai|saudi arabia|qatar|singapore|malaysia|indonesia|philippines|vietnam|thailand|china|hong kong|taiwan|japan|korea|australia|new zealand|mexico|brazil|argentina|colombia|chile|peru|costa rica|emea|apac|latam|europe|london|dublin|berlin|munich|paris|madrid|barcelona|lisbon|amsterdam|warsaw|krakow|bucharest|stockholm|toronto|vancouver|montreal|ontario|quebec|bangalore|bengaluru|hyderabad|pune|mumbai|delhi|gurgaon|gurugram|noida|chennai|sydney|melbourne|tokyo|seoul|shanghai|beijing|tel aviv|sao paulo|são paulo|mexico city|zurich)\b", re.I)


def region(loc):
    """'us', 'other', or '' when the listing does not say."""
    loc = re.sub(r"\bbeth israel\b", "", loc or "", flags=re.I)       # a hospital name, not the country
    parts = [p for p in re.split(r"\s*[;|]\s*|\s+or\s+", loc) if p]
    seen = set()
    for p in parts:
        if re.search(r"\b(united states|usa)\b|^georgia$", p.strip(), re.I) or CLEAR_CODE.search(p): seen.add("us")
        elif ELSEWHERE.search(p): seen.add("other")
        elif US_WORD.search(p) or US_CODE.search(p): seen.add("us")
    return "us" if "us" in seen else "other" if seen else ""


# ---------- fetching ----------
UA = "data-jobs-radar/1.0 (personal job search tool)"


class NotReached(Exception):
    """Out of time for this scan. The board goes first next time."""


class Pace:
    """Spaces out requests to one service, and backs off when it says 'too many requests'."""
    def __init__(self, gap=0.06):
        self.floor = self.gap = gap
        self.next = self.pause = self.slowed = 0.0
        self.lock = threading.Lock()

    def wait(self):
        while True:
            with self.lock:
                now = time.monotonic()
                if now >= self.pause:
                    at = max(now, self.next)
                    self.next = at + self.gap
                else:
                    at = None
                    until = self.pause
            if DEADLINE and max(now, at or until) > DEADLINE: raise NotReached("out of time")
            if at is None:
                time.sleep(until - now + 0.01)
                continue
            time.sleep(max(0, at - now))
            if time.monotonic() >= self.pause: return

    def too_fast(self, seconds):
        with self.lock:
            now = time.monotonic()
            if now - self.slowed > 2:            # several requests fail together; slow down once
                self.gap = min(self.gap * 1.6, max(2.0, self.floor * 2))
                self.slowed = now
            self.pause = max(self.pause, now + seconds)
            self.next = max(self.next, self.pause)

    def fine(self):
        with self.lock: self.gap = max(self.floor, self.gap * 0.995)


PACES, PACES_LOCK, DEADLINE = {}, threading.Lock(), None


def pace_for(url):
    host = urllib.parse.urlparse(url).netloc
    if host.endswith("myworkdayjobs.com"): host = host.split(".", 1)[1]   # companies on one Workday cluster share a limit
    floor = 4.0 if "/api/pcsx/" in url else 0.5 if host == "apply.workable.com" else 0.06
    with PACES_LOCK: return PACES.setdefault(host, Pace(floor))


class Network:
    """Notices when this computer's own connection is failing, and makes every request wait for it to come back."""
    def __init__(self):
        self.lock, self.recent, self.until, self.waits = threading.Lock(), [], 0, 0
        self.slots = threading.BoundedSemaphore(40)      # requests in flight at once, to go easy on home routers and VPNs

    def wait(self):
        while time.monotonic() < self.until:
            if DEADLINE and self.until > DEADLINE: raise NotReached("out of time")
            time.sleep(max(0.01, self.until - time.monotonic()))

    def note(self, url, worked):
        """One site failing is that site's problem. Several unrelated sites failing together is ours."""
        name = ".".join((urllib.parse.urlparse(url).hostname or "").split(".")[-2:])
        with self.lock:
            now = time.monotonic()
            self.recent = [x for x in self.recent if now - x[0] < 15] + [(now, name, worked)]
            bad = [x for x in self.recent if not x[2]]
            if worked or now < self.until or len({x[1] for x in bad}) < 4 or len(bad) * 2 < len(self.recent): return
            self.waits += 1
            pause = min(15 * self.waits, 60)
            self.until, self.recent = now + pause, []
        print(f"  Your internet connection is refusing or dropping requests. Waiting {pause} seconds, then carrying on.", flush=True)


NETWORK = Network()


def dropped(e):
    """True for a connection that was refused, reset or cut off, which is usually worth another try."""
    return isinstance(getattr(e, "reason", e), (ConnectionError, http.client.RemoteDisconnected))


def get(url, body=None, tries=6, raw_text=False, headers=None):
    pace, drops = pace_for(url), 0
    for attempt in range(tries):
        NETWORK.wait()
        pace.wait()
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xml" if raw_text else "application/json", "Accept-Encoding": "gzip", "Accept-Language": "en-US"})
        if body is not None:
            req.data = json.dumps(body).encode()
            req.add_header("Content-Type", "application/json")
        for k, v in (headers or {}).items(): req.add_header(k, v)
        try:
            with NETWORK.slots, urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
                if raw[:2] == b"\x1f\x8b":
                    raw = gzip.decompress(raw)
            pace.fine()
            NETWORK.note(url, True)
            if raw_text: return raw.decode("utf-8", "replace")
            try:
                return json.loads(raw)
            except ValueError:
                raise ValueError("answered with a web page instead of data") from None
        except urllib.error.HTTPError as e:
            NETWORK.note(url, True)                       # an error page is still an answer
            if e.code != 429 or attempt == tries - 1: raise
            after = (e.headers.get("Retry-After") if e.headers else "") or ""
            pace.too_fast(min(int(after), 120) if after.isdigit() else min(3 * 2 ** attempt, 60))
        except OSError as e:
            NETWORK.note(url, False)
            if not dropped(e): raise
            drops += 1
            if drops == 3 or attempt == tries - 1: raise NotReached("connection dropped") from None
            wait = 2 * drops
            if DEADLINE and time.monotonic() + wait > DEADLINE: raise NotReached("out of time") from None
            time.sleep(wait)


class Lanes:
    """Runs work with a separate group of workers per hiring system, so a slow one can't hold up the rest."""
    def __init__(self, workers=8, label=""):
        self.workers, self.label = workers, label

    def map(self, fn, items):
        items, done, lock = list(items), [0], threading.Lock()
        out, lanes = [None] * len(items), {}
        for i, x in enumerate(items):
            b = x[0] if isinstance(x, tuple) else x
            lanes.setdefault(b["slug"].split("/")[0].split(".", 1)[1] if b["platform"] == "workday" else b["platform"], []).append(i)

        def one(i):
            out[i] = fn(items[i])
            with lock:
                done[0] += 1
                if self.label and done[0] % 500 == 0: print(f"  {done[0]} of {len(items)} {self.label}", flush=True)
        pools = [ThreadPoolExecutor(self.workers) for _ in lanes]
        for f in [p.submit(one, i) for p, idx in zip(pools, lanes.values()) for i in idx]: f.result()
        for p in pools: p.shutdown()
        return out


def time_limit(minutes):
    global DEADLINE
    DEADLINE = time.monotonic() + minutes * 60 if minutes else None


def ts(iso):
    if not iso: return None
    try:
        iso = re.sub(r"\.\d+", "", iso.replace("Z", "+00:00"))
        iso = re.sub(r"([+-]\d\d)(\d\d)$", r"\1:\2", iso)
        d = datetime.fromisoformat(iso)
        return int((d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp())
    except ValueError:
        return None


LAB_BOARDS = set()       # addresses of employers where lab work is searched for too


def words(slug, *usual):
    return usual + science.SEARCHES if slug in LAB_BOARDS else usual


def job(id_, title, loc, url, posted, exact=True, pay="", remote=False, text=None, **more):
    return dict(id=str(id_), title=" ".join((title or "").split()), loc=(loc or "").strip(), url=url, posted=posted, exact=exact, pay=pay or "", remote=bool(remote), text=text, **more)


def greenhouse(slug):
    for j in get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs").get("jobs", []):
        loc = (j.get("location") or {}).get("name") or ""
        yield job(j["id"], j["title"], loc, j["absolute_url"], ts(j.get("first_published") or j.get("updated_at")), bool(j.get("first_published")), remote="remote" in loc.lower())


def lever(slug):
    for j in get(f"https://api.lever.co/v0/postings/{slug}?mode=json"):
        c = j.get("categories") or {}
        locs = c.get("allLocations") or [c.get("location") or ""]
        if j.get("country") == "US" and not any(region(x) == "us" for x in locs): locs = locs + ["United States"]
        s = j.get("salaryRange") or {}
        pay = f"{s.get('currency', '')} {s['min']:,.0f} – {s['max']:,.0f}".strip() if s.get("min") and s.get("max") else ""
        # Lever gives the creation date, which can be before the job went public.
        yield job(j["id"], j["text"], "; ".join(x for x in locs if x), j["hostedUrl"], (j.get("createdAt") or 0) // 1000 or None, False, pay, j.get("workplaceType") == "remote",
                  " ".join([j.get("descriptionPlain") or "", *(plain(x.get("content")) for x in j.get("lists") or []), j.get("additionalPlain") or ""]))


def ashby(slug):
    for j in get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true").get("jobs", []):
        if j.get("isListed") is False: continue
        locs = [j.get("location") or ""] + [x.get("location", "") for x in j.get("secondaryLocations") or []]
        country = ((j.get("address") or {}).get("postalAddress") or {}).get("addressCountry") or ""
        if country and not region(locs[0]): locs[0] = f"{locs[0]}, {country}".strip(", ")
        yield job(j["id"], j["title"], "; ".join(x for x in locs if x), j["jobUrl"], ts(j.get("publishedAt")), True, (j.get("compensation") or {}).get("compensationTierSummary"), j.get("isRemote"),
                  j.get("descriptionPlain") or plain(j.get("descriptionHtml")))


def smartrecruiters(slug):
    offset = 0
    while offset < 2000:
        d = get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100&offset={offset}")
        rows = d.get("content", [])
        for j in rows:
            l = j.get("location") or {}
            country = (l.get("country") or "").upper()
            country = "United States" if country == "US" else country
            loc = ", ".join(x for x in (l.get("city"), l.get("region"), country) if x)
            r = job(j["id"], j["name"], loc, f"https://jobs.smartrecruiters.com/{slug}/{j['id']}", ts(j.get("releasedDate")), True, remote=l.get("remote"))
            if country: r["region"] = "us" if country == "United States" else "other"
            yield r
        offset += len(rows)
        if not rows or offset >= d.get("totalFound", 0): return


def workday_urls(slug):
    """(data address, public address) for nvidia.wd5.myworkdayjobs.com/Site or wd1.myworkdaysite.com/recruiting/wf/Site"""
    host, site = slug.split("/", 1)
    if host.endswith("myworkdaysite.com"):
        tenant, site = site.split("/")[1:3]
        return f"https://{host}/wday/cxs/{tenant}/{site}", f"https://{host}/en-US/recruiting/{tenant}/{site}"
    return f"https://{host}/wday/cxs/{host.split('.')[0]}/{site}", f"https://{host}/{site}"


def workday(slug):
    base, public = workday_urls(slug)
    api = base + "/jobs"
    seen = set()
    for query, pages in (("data", 2), ("analytics", 1), ("machine learning", 1), ("program manager", 1), ("analyst", 1), ("project manager", 1), ("business intelligence", 1), *((w, 1) for w in words(slug))):
        for page in range(pages):
            rows = get(api, {"appliedFacets": {}, "limit": 20, "offset": page * 20, "searchText": query}).get("jobPostings") or []
            for j in rows:
                path = j.get("externalPath")
                if not path or path in seen or not j.get("title"): continue
                seen.add(path)
                loc = j.get("locationsText") or ""
                if not loc or re.match(r"\d+ Locations?", loc):
                    bits = path.split("/")
                    first = bits[2].replace("-", " ") if len(bits) > 3 else ""
                    loc = f"{first} ({loc})" if first and loc else first or loc
                m = re.search(r"(\d+)\+? days? ago", j.get("postedOn") or "", re.I)
                txt = (j.get("postedOn") or "").lower()
                days = 0 if "today" in txt else 1 if "yesterday" in txt else int(m[1]) if m else None
                yield job(path, j["title"], loc, public + path, None if days is None else int(time.time()) - days * DAY, False, remote="remote" in (loc + str(j.get("remoteType"))).lower())
            if len(rows) < 20: break


# ---------- startup job sites that offer a public feed ----------
def lines(markup):
    """Split a post into its lines, keeping the text only."""
    text = re.sub(r"<p>|</p>|<br\s*/?>|</?li>|\n", "\n", markup or "")
    text = html.unescape(re.sub(r"<[^>]+>", "", text))
    return [" ".join(x.split()).strip(" -*\u2022\u2013\u2014") for x in text.split("\n") if x.strip()]


def links(markup):
    return [html.unescape(u) for u in re.findall(r'href="([^"]+)"', markup or "")]


def singular(title):
    return re.sub(r"(engineer|scientist|analyst|manager|researcher|developer|architect)s\b", r"\1", title, flags=re.I)


def is_role(text):
    return len(text) <= 90 and len(text.split()) <= 12 and not text.endswith((".", "!", "?", ":")) and bool(classify(singular(text)) or wider(singular(text)))


def hn_post(c):
    """Turn one 'Who is hiring?' comment into jobs. Header lines look like: Company | Role | Place | Remote | Visa"""
    text = c.get("text") or ""
    ls = lines(text)
    if not ls or "|" not in ls[0]: return
    parts = [p.strip() for p in ls[0].split("|") if p.strip()]
    company = re.sub(r"\s*[(\[].*?[)\]]|https?://\S+", "", parts[0]).strip(" ,:-")
    if not company or len(company) > 60: return
    split = [x.strip() for p in parts[1:] for x in re.split(r",|;|/(?= )|\band\b", p)]
    roles = [x for x in split if is_role(x)] or [p for p in parts[1:] if is_role(p)]
    roles += [x for x in ls[1:] if is_role(x)]
    out = [p for p in parts[1:] if not is_role(p)]
    loc = "; ".join(p for p in out if region(p) or re.search(r"\b(remote|on-?site|hybrid)\b", p, re.I))[:120]
    urls = links(text)
    url = next((u for u in urls if parse_link(u)), None) or next((u for u in urls if u.startswith("http")), None) or f"https://news.ycombinator.com/item?id={c['id']}"
    for i, role in enumerate(list(dict.fromkeys(singular(x) for x in roles))[:5]):
        j = job(f"{c['id']}-{i}", role, loc, url, c.get("created_at_i"), True, remote=bool(re.search(r"\bremote\b", ls[0], re.I)), text=" ".join(ls))
        j.update(company=company, via="Hacker News", sector="startup")
        if re.search(r"\bvisa\b", ls[0], re.I) and visa_says(ls[0]) == "silent" and not re.search(r"\bno\b[^|]*visa", ls[0], re.I): j["visa_hint"] = "yes"
        yield j


def hackernews():
    api = "https://hn.algolia.com/api/v1"
    threads = [h for h in get(f"{api}/search_by_date?query=hiring&tags=story,author_whoishiring&hitsPerPage=6")["hits"] if "who is hiring" in h["title"].lower()]
    for c in get(f"{api}/items/{threads[0]['objectID']}").get("children") or [] if threads else []:
        yield from hn_post(c)
    for h in get(f"{api}/search_by_date?tags=job&hitsPerPage=50")["hits"]:
        m = re.match(r"(.+?) (?:\(YC \w+\) )?is hiring\b(?: across)?(?: an?\b)?\s*(.*)", h["title"], re.I)
        role = singular(m[2]) if m else ""
        if not role or not (classify(role) or wider(role)): continue
        j = job(h["objectID"], role, "", h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}", h["created_at_i"], True, text=h["title"] + " " + plain(h.get("job_text")))
        j.update(company=m[1].strip(), via="Hacker News", sector="startup")
        yield j


def remoteok():
    # Their terms ask for a normal link to the job on Remote OK and a mention of the source. The page does both.
    for x in get("https://remoteok.com/api"):
        if not x.get("position"): continue
        lo, hi = x.get("salary_min") or 0, x.get("salary_max") or 0
        j = job(x["id"], x["position"], x.get("location") or "Remote", x["url"], int(x.get("epoch") or 0) or None, True, f"USD {lo:,} \u2013 {hi:,}" if lo and hi else "", True, plain(x.get("description")) or " ")
        j.update(company=(x.get("company") or "Company not named").strip(), via="Remote OK")
        yield j


# ---------- research job boards, for the second section of the page ----------
NOT_FOR_GRADUATES = re.compile(r"\bpost-?\s?doc\w*|\bprofessors?\b|\bfaculty\b|\bgroup leader|\bprincipal investigator|\btenure|\bdirector\b|\bhead of\b", re.I)


def fens():
    """The Federation of European Neuroscience Societies' job market: a table with a deadline for every job."""
    seen = set()
    for n in range(1, 13):
        page = get("https://www.fens.org/careers/job-market" + (f"/page/{n}" if n > 1 else ""), raw_text=True)
        fresh = 0
        for tr in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, re.S):
            link = re.search(r'href="([^"]*/job-market/job/(\d+)/?)"', tr)
            cells = [plain(c).strip(" .") for c in re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S)]
            if not link or len(cells) < 8 or link[2] in seen: continue
            seen.add(link[2])
            fresh += 1
            title, kind, place = cells[1], cells[2], ", ".join(x for x in cells[4:6] if x)
            if re.match(r"https?://\S+$", title): title = f"{kind or 'Position'} at {cells[3] or 'an institution not named'}"
            if NOT_FOR_GRADUATES.search(kind) or NOT_FOR_GRADUATES.search(title): continue
            j = job(link[2], title, place, urllib.parse.urljoin("https://www.fens.org/", html.unescape(link[1])), day(cells[7]), False, day=True)
            j.update(company=cells[3] or "Institution not named", via="FENS", lab_is=science.area(title) or "Neuroscience", deadline=day(cells[6]),
                     kind="PhD position" if re.search(r"ph\.?\s?d", kind, re.I) else "Internship" if "intern" in kind.lower() else "")
            yield j
        if not fresh: break


FEEDS = dict(hackernews=(hackernews, "Hacker News"), remoteok=(remoteok, "Remote OK"), fens=(fens, "FENS job market"))


def feed(slug):
    return FEEDS[slug][0]()


# ---------- other hiring systems ----------
def oracle_url(host, what, expand, finder):
    return f"https://{host}/hcmRestApi/resources/latest/{what}?onlyData=true&expand={expand}&finder=" + urllib.parse.quote(finder, safe=";,=")


def oracle(slug):
    """slug looks like jpmc.fa.oraclecloud.com/CX_1001"""
    host, site = slug.split("/", 1)
    seen, cutoff = set(), time.time() - 15 * DAY

    def page(extra, offset=0):
        d = get(oracle_url(host, "recruitingCEJobRequisitions", "requisitionList.secondaryLocations", f"findReqs;siteNumber={site},facetsList=NONE,limit=200,offset={offset},sortBy=POSTING_DATES_DESC{extra}"))
        return (d.get("items") or [{}])[0].get("requisitionList") or []

    def rows():
        for n in range(3):                       # newest 600 jobs of any kind
            got = page("", n * 200)
            yield from got
            if len(got) < 200 or (ts(got[-1].get("PostedDate")) or 0) < cutoff: return
        for word in words(slug, "data", "analytics", "machine learning", "program manager", "analyst"):   # very big employers
            yield from page(f',keyword="{word}"')
    for j in rows():
        if j["Id"] in seen: continue
        seen.add(j["Id"])
        locs = [j.get("PrimaryLocation") or ""] + [x.get("Name") or "" for x in j.get("secondaryLocations") or []]
        r = job(j["Id"], j["Title"], "; ".join(x for x in locs if x), f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{j['Id']}",
                ts(j.get("PostedDate")), False, remote="REMOTE" in (j.get("WorkplaceTypeCode") or "") or "remote" in locs[0].lower(), day=True)
        codes = {j.get("PrimaryLocationCountry")} | {x.get("CountryCode") for x in j.get("secondaryLocations") or []}
        if codes - {None}: r["region"] = "us" if "US" in codes else "other"
        yield r


def eightfold(slug):
    """slug looks like apply.careers.microsoft.com/microsoft.com. These sites allow very few requests, so ask narrowly."""
    host, domain = slug.split("/", 1)
    seen = set()
    for word in ("data scientist", "data engineer", "data analyst", "applied scientist", "analytics", "technical program manager"):
        d = get(f"https://{host}/api/pcsx/search?" + urllib.parse.urlencode(dict(domain=domain, query=word, location="United States", start=0, sort_by="timestamp")))
        for j in (d.get("data") or {}).get("positions") or []:
            if j["id"] in seen: continue
            seen.add(j["id"])
            yield job(j["id"], j["name"], "; ".join(j.get("standardizedLocations") or j.get("locations") or []), f"https://{host}{j['positionUrl']}", j.get("postedTs"), True, remote=j.get("workLocationOption") == "remote")


def google(slug):
    """Google publishes all its openings in one public file."""
    feed_xml = get("https://www.google.com/about/careers/applications/jobs/feed.xml", raw_text=True)

    def tag(block, name):
        m = re.search(rf"<{name}>(.*?)</{name}>", block, re.S)
        return html.unescape(html.unescape(m[1])).strip() if m else ""
    for block in re.findall(r"<job>(.*?)</job>", feed_xml, re.S):
        where = ["; ".join([", ".join(x for x in (tag(p, "city"), tag(p, "state"), tag(p, "country")) if x)]) for p in re.findall(r"<location>(.*?)</location>", block, re.S)]
        id_ = tag(block, "jobid")
        j = job(id_, tag(block, "title"), "; ".join(where), tag(block, "url") or f"https://www.google.com/about/careers/applications/jobs/results/{id_}", ts(tag(block, "published")), True, text=plain(tag(block, "description")) or " ")
        j["company"] = {"deepmind": "Google DeepMind", "youtube": "YouTube"}.get(tag(block, "employer").lower(), "Google")
        yield j


def workable(slug):
    for j in get(f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true").get("jobs", []):
        loc = ", ".join(x for x in (j.get("city"), j.get("state"), j.get("country")) if x)
        yield job(j["shortcode"], j["title"], loc, j.get("shortlink") or j["url"], ts(j.get("published_on")), False, remote=j.get("telecommuting"), text=plain(j.get("description")) or " ", day=True)


def rippling(slug):
    d, seen = get(f"https://api.rippling.com/platform/api/ats/v1/board/{slug}/jobs"), {}
    for j in d if isinstance(d, list) else d.get("items") or []:
        place = (j.get("workLocation") or {}).get("label") or (j.get("workLocation") or {}).get("name") or ""
        if j["uuid"] in seen: seen[j["uuid"]]["loc"] += "; " + place
        else: seen[j["uuid"]] = job(j["uuid"], j["name"], place, j["url"], None, False, remote="remote" in place.lower(), undated=True, day=True)
    yield from seen.values()


def bamboohr(slug):
    for j in get(f"https://{slug}.bamboohr.com/careers/list").get("result") or []:
        a, b = j.get("location") or {}, j.get("atsLocation") or {}
        loc = ", ".join(x for x in (a.get("city") or b.get("city"), a.get("state") or b.get("state") or b.get("province"), b.get("country")) if x)
        yield job(j["id"], j["jobOpeningName"], loc, f"https://{slug}.bamboohr.com/careers/{j['id']}", None, False, remote=j.get("isRemote") or str(j.get("locationType")) == "1", undated=True, day=True)


def icims(slug):
    seen = set()
    for word in words(slug, "data", "analyst"):
        for n in range(3):
            page = get(f"https://{slug}/jobs/search?ss=1&in_iframe=1&pr={n}&searchKeyword={word}", raw_text=True)
            fresh = 0
            for card in page.split("iCIMS_JobCardItem")[1:]:
                link, title = re.search(r'href="([^"]*/jobs/(\d+)/[^"/]+/job)', card), re.search(r"<h3\b[^>]*>(.*?)</h3>", card, re.S)
                if not link or not title or link[2] in seen: continue
                seen.add(link[2]); fresh += 1
                loc = re.search(r'field-label[^>]*>\s*(?:Job )?Location[^<]*</span>\s*<span[^>]*>(.*?)</span>', card, re.S)
                loc = re.sub(r"\bUS-([A-Z]{2})-([^|]+)", r"\2, \1, United States", plain(loc[1])) if loc else ""
                yield job(link[2], plain(title[1]), loc.replace(" | ", "; "), urllib.parse.urljoin(f"https://{slug}/", html.unescape(link[1])), None, False, remote="remote" in loc.lower(), undated=True, day=True)
            if fresh < 10: break


def jazzhr(slug):
    page, seen = get(f"https://{slug}.applytojob.com/apply", raw_text=True), set()
    for card in re.findall(r"<li\b[^>]*list-group-item[^>]*>(.*?)</li>", page, re.S) or [page]:
        for link, title in re.findall(r'<a\b[^>]*href="([^"]*/apply/\w{6,}[^"]*)"[^>]*>(.*?)</a>', card, re.S):
            url = urllib.parse.urljoin(f"https://{slug}.applytojob.com/", html.unescape(link)).split("?")[0]
            id_ = url.split("/apply/")[1].split("/")[0]
            if id_ in seen or not plain(title): continue
            seen.add(id_)
            loc = re.search(r"map-marker[^>]*>\s*</i>(.*?)(?:<|$)", card, re.S) if card is not page else None
            loc = plain(loc[1]) if loc else ""
            yield job(id_, plain(title), loc, url, None, False, remote="remote" in loc.lower(), undated=True, day=True)


def day(text):
    """Timestamp for the date formats seen on SuccessFactors and Jobvite pages."""
    text = " ".join((text or "").split())
    for form in ("%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%m/%d/%Y", "%m/%d/%y", "%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%a %b %d %H:%M:%S UTC %Y"):
        try:
            return int(datetime.strptime(text, form).replace(tzinfo=timezone.utc).timestamp())
        except ValueError:
            pass
    return ts(text)


def successfactors(slug):
    """slug is the career site's address, like jobs.pseg.com or careers.ey.com/ey"""
    seen, cutoff = set(), time.time() - 15 * DAY
    searches = [(w, "") for w in words(slug, "data", "analytics", "analyst", "program manager", "project manager")]
    for word, place in searches:
        start = 0
        for turn in range(3):
            page = get(f"https://{slug}/search/?" + urllib.parse.urlencode(dict(q=word, locationsearch=place, sortColumn="referencedate", sortDirection="desc", startrow=start)), raw_text=True)
            rows = re.findall(r'<tr\b[^>]*class="[^"]*data-row.*?</tr>', page, re.S) or re.findall(r'<li\b[^>]*class="[^"]*job-tile.*?</li>', page, re.S)
            posted = None
            for row in rows:
                a = re.search(r'<a\b(?=[^>]*jobTitle-link)[^>]*href="([^"]+)"[^>]*>(.*?)</a>', row, re.S)
                id_ = a and re.search(r"/(\d{5,})/?(?:[?#]|$)", html.unescape(a[1]))
                if not id_: continue
                loc = re.search(r'class="jobLocation"[^>]*>(.*?)</span>', row, re.S) or re.search(r'section-(?:location|city)-value"[^>]*>(.*?)</div>', row, re.S)
                when = re.search(r'class="jobDate[^"]*"[^>]*>(.*?)</span>', row, re.S) or re.search(r'section-date-value"[^>]*>(.*?)</div>', row, re.S)
                loc, posted = re.sub(r"\s*\+\d+ more.*", "", plain(loc[1])) if loc else "", day(plain(when[1])) if when else None
                if id_[1] in seen: continue
                seen.add(id_[1])
                j = job(id_[1], plain(a[2]), loc, urllib.parse.urljoin(f"https://{slug}/", html.unescape(a[1])), posted, False, remote="remote" in loc.lower(), undated=posted is None, day=True)
                country = re.search(r"(?:^|,\s*)([A-Z]{2,3})(,\s*[\w -]*\d[\w -]*)?$", loc)        # City, State, Country, Postcode
                if country and (country[1] not in STATES or country[2] or loc.count(",") >= 2): j["region"] = "us" if country[1] in ("US", "USA") else "other"
                yield j
            start += len(rows)
            if len(rows) < 10 or (posted and posted < cutoff): break
            if turn == 2 and not place: searches.append((word, "US"))       # too big to read whole, so ask for US jobs too


def avature(slug):
    """slug looks like apply.deloitte.com/en_US/careers"""
    seen, kind = set(), "folder" if slug.startswith("careers.bain.com") else "job"
    search = "OpenRoles" if slug.startswith("careers.twosigma.com") else "SearchJobs"
    for word in words(slug, "data", "analytics", "analyst", "machine learning", "project manager", "program manager"):
        start = 0
        for _ in range(5):
            page = get(f"https://{slug}/{search}/{urllib.parse.quote(word)}?{kind}Sort=postedDate&{kind}SortDirection=DESC&{kind}Offset={start}", raw_text=True)
            fresh = 0
            cards = re.split(r'<(?:article|div)\b[^>]*class="[^"]*article--(?:result|jobs)\b', page)[1:]
            if not any("Detail/" in c for c in cards):       # other page designs: cut the page at each job link instead
                cards = re.split(r'(?=<a\b[^>]*href="[^"]*/(?:JobDetail|FolderDetail)/)', page)[1:]
            for card in cards:
                a = re.search(r'<a\b[^>]*href="([^"]*/(?:JobDetail|FolderDetail)/[^"]*?(\d+)/?)(?:\?[^"]*)?"[^>]*>(.*?)</a>', card, re.S)
                if not a or a[2] in seen or not plain(a[3]): continue
                seen.add(a[2]); fresh += 1
                rest = re.split(r"\bLearn more\b|\bApply\b|\bView role\b|\bMore Information\b", plain(card[a.end():].split("</article>")[0]))[0]
                spot = re.search(r"list-item-location[^>]*>(.*?)</span>", card, re.S)
                spots = [x.strip(" .") for x in rest.split("Role ID")[0].split("•")] if "•" in rest else []
                spots = [x for x in spots if region(x)]
                loc = plain(spot[1]) if spot else "; ".join(dict.fromkeys(spots))[:200] if spots else next((x.strip(" .") for x in reversed(rest.split("|")) if region(x)), "")[:120]
                if not loc and kind == "folder": loc = rest.strip(" .|")[:120]
                when = re.search(r"\b(\d{1,2}-[A-Z][a-z]{2}-\d{4})\b", rest)
                posted = day(when[1]) if when else None
                yield job(a[2], plain(a[3]), loc, urllib.parse.urljoin(f"https://{slug}/", html.unescape(a[1])), posted, False, remote="remote" in loc.lower(), undated=posted is None, day=True)
            start += fresh
            if fresh < 6: break


# Companies with their own career site that publish a list of job pages for search engines:
# sitemap address, pattern for (link, name in the link, id), and whether a bigger id means newer.
SITEMAPS = {
    "cognizant": ("https://careers.cognizant.com/sitemap.xml", r"(https://careers\.cognizant\.com/global-en/jobs/(\d+)/([^/<]+)/)", "id name", True),
    "wipro": ("https://careers.wipro.com/sitemap.xml", r"(https://careers\.wipro\.com/job/([^/<]+)/(\d+)/)", "name id", True),
    "hcltech": ("https://careers.hcltech.com/sitemap.xml", r"(https://careers\.hcltech\.com/job/([^/<]+)/(\d+)/)", "name id", True),
    "epam": ("https://careers.epam.com/sitemap.xml.gz", r"(https://careers\.epam\.com/en/vacancy/([^/<]+?)-(blt\w+)_en)\b", "name id", False),
}


def sitemap(slug):
    address, pattern, order, newest = SITEMAPS[slug]
    text, jobs_ = get(address, raw_text=True), {}
    for link, x, y in re.findall(pattern, text):
        id_, name = (x, y) if order == "id name" else (y, x)
        name = re.sub(r"\s+", " ", urllib.parse.unquote(html.unescape(name)).replace("-", " ")).strip()
        if re.search(r"\bIND\b", name): continue                      # Wipro marks its India jobs this way
        if classify(name) or wider(name): jobs_[id_] = (link, name)
    rows = sorted(jobs_.items(), key=lambda kv: int(kv[0]) if newest else 0, reverse=newest)
    rows.sort(key=lambda kv: classify(kv[1][1]) is None)    # clear data titles always make the cut
    for id_, (link, name) in rows[:400]:
        yield job(id_, name.title() if name.islower() else name, "", link, None, False, undated=True, day=True, rough=True)


def own_page(b, f):
    """Read the real title, place and date from a job page found through a sitemap."""
    page = re.sub(r"(?s)<(script|style).*?</\1>", " ", get(f["url"], raw_text=True))
    head = plain((re.search(r"<title[^>]*>(.*?)</title>", page, re.S) or ["", ""])[1])
    h1 = re.search(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)
    text = plain(page)
    if b["slug"] == "cognizant":                                      # "Data Engineer, Dublin, Dublin, Ireland | Cognizant Careers"
        title, _, rest = head.split(" | ")[0].partition(", ")
        where = re.search(r"\bLocation:?:?\s+([^/]{2,60} / [A-Z][A-Za-z ]+?)(?=\s*\.? (?:Job|Work|Date|Travel|\. ))", text)
        f["title"], f["loc"] = plain(h1[1]) if h1 else title, (where[1].replace(" / ", ", ") if where else rest)
    elif b["slug"] == "epam":
        f["title"] = plain(h1[1]) if h1 else head.split(" | ")[0]
        where = page[h1.end():].split("<button")[0] if h1 else ""
        f["loc"] = re.sub(r"\s+,", ",", plain(where))[:120]
    else:
        f["title"] = re.sub(r"\s+Job Details$", "", head.split(" | ")[0]) or f["title"]
        parts = [re.search(rf"\b{k}\s*:\s*(.{{2,50}}?)(?=\s*\.? *(?:[A-Z][A-Za-z/]+(?: [A-Z][A-Za-z/]+){{0,3}}\s*:|$))", text) for k in ("City", "State/Province", "Country(?:/Region)?")]
        f["loc"] = ", ".join(p[1].strip(" .") for p in parts if p)
    when = re.search(r"\b(?:Date published|Posting Start Date|Posting Date|Date)\s*:*\s*([A-Z][a-z]{2} \d{1,2},? \d{4}|\d{1,2}/\d{1,2}/\d{2,4})", text)
    meta = re.search(r'itemprop="datePosted"[^>]*content="([^"]+)"', page)
    f["posted"] = day(meta[1]) if meta else day(when[1]) if when else None
    f["remote"] = "remote" in f["loc"].lower()
    return text[:40000]


def taleo(slug):
    """slug looks like textron.taleo.net/careersection/textron"""
    host, section = slug.split("/careersection/")
    shell = get(f"https://{host}/careersection/{section}/jobsearch.ftl?lang=en", raw_text=True)
    portal = re.search(r"[?&]portal=(\d+)", shell) or re.search(r"""portal(?:Id|No)?["']?\s*[:=]\s*["']?(\d{5,})""", shell)
    if not portal: raise ValueError("no public job list")
    seen = set()
    for word in words(slug, "data", "analytics", "analyst"):
        for n in (1, 2):
            body = {"multilineEnabled": False, "sortingSelection": {"sortBySelectionParam": "3", "ascendingSortingOrder": "false"},
                    "fieldData": {"fields": {"KEYWORD": word, "LOCATION": ""}, "valid": True}, "filterSelectionParam": {"searchFilterSelections": []},
                    "advancedSearchFiltersSelectionParam": {"searchFilterSelections": []}, "pageNo": n}
            d = get(f"https://{host}/careersection/rest/jobboard/searchjobs?lang=en&portal={portal[1]}", body, headers={"tz": "GMT-08:00", "tzname": "America/Los_Angeles", "X-Requested-With": "XMLHttpRequest"})
            rows = d.get("requisitionList") or []
            for x in rows:
                id_, cols = str(x.get("contestNo") or x.get("jobId") or ""), [plain(str(c or "")) for c in x.get("column") or []]
                if not id_ or id_ in seen or not cols: continue
                seen.add(id_)
                dates = [day(c) for c in cols[1:]]
                loc = next((c for c in cols[1:] if c.startswith("[") or region(c.replace("-", ", "))), next((c for c in cols[1:] if c and not day(c)), ""))
                loc = "; ".join(re.findall(r'"([^"]+)"', loc)) or loc
                posted = next((t for t in dates if t), None)
                us = re.search(r"\b(United States|USA?)\b", loc)
                more = {"region": "us"} if us else {}
                yield job(id_, cols[0], loc.replace("-", ", "), f"https://{host}/careersection/{section}/jobdetail.ftl?job={urllib.parse.quote(id_)}&lang=en", posted, False,
                          remote="remote" in loc.lower(), undated=posted is None, day=True, **more)
            if len(rows) < 20: break


def hibob(slug):
    d = get(f"https://{slug}.careers.hibob.com/api/job-ad", headers={"companyidentifier": slug})
    for j in d.get("jobAdDetails") or []:
        loc = ", ".join(x for x in (j.get("site"), j.get("country")) if x)
        text = " ".join(plain(j.get(k)) for k in ("description", "responsibilities", "requirements", "benefits"))
        yield job(j["id"], j.get("title"), loc, f"https://{slug}.careers.hibob.com/jobs/{j['id']}", ts(j.get("publishedAt")), bool(j.get("publishedAt")), remote=j.get("workspaceTypeId") == "remote", text=text or " ")


def phenom(slug):
    """slug is the address and path of the job pages, like careers.bcg.com/global/en"""
    host, seen = slug.split("/")[0], set()
    for word in words(slug, "data", "analytics", "machine learning", "analyst", "project manager", "program manager"):
        d = get(f"https://{host}/widgets", {"lang": "en_us", "ddoKey": "refineSearch", "pageName": "search-results", "siteType": "external", "jobs": True, "counts": True, "from": 0, "size": 100,
                                              "keywords": word, "sort": {"order": "desc", "field": "postedDate"}, "all_fields": ["country"], "selected_fields": {}})
        for j in ((d.get("refineSearch") or {}).get("data") or {}).get("jobs") or []:
            id_ = str(j.get("jobId") or "")
            if not id_ or id_ in seen: continue
            seen.add(id_)
            many = [x if isinstance(x, str) else x.get("location") or "" for x in j.get("multi_location") or []]
            loc = "; ".join(x for x in many if x) or j.get("location") or ", ".join(x for x in (j.get("city"), j.get("state"), j.get("country")) if x)
            yield job(id_, html.unescape(j.get("title") or ""), loc, f"https://{slug}/job/{id_}", ts(j.get("postedDate")), False, remote="remote" in loc.lower(), day=True)


def jobvite(slug):
    eid = re.search(r"""companyEId\s*[:=]\s*['"]([\w-]{4,40})['"]""", get(f"https://jobs.jobvite.com/{slug}", raw_text=True))
    if not eid: raise ValueError("board not found")
    feed_xml = get(f"https://app.jobvite.com/CompanyJobs/Xml.aspx?c={eid[1]}", raw_text=True)

    def tag(block, name):
        m = re.search(rf"<{name}>(.*?)</{name}>", block, re.S)
        return re.sub(r"^\s*<!\[CDATA\[|\]\]>\s*$", "", m[1]) if m else ""
    for block in re.findall(r"<job>(.*?)</job>", feed_xml, re.S):
        loc = plain(tag(block, "location"))
        yield job(plain(tag(block, "id")), plain(tag(block, "title")), loc, html.unescape(tag(block, "detail-url")).strip(), day(plain(tag(block, "date"))), False,
                  remote="remote" in loc.lower(), text=plain(tag(block, "description")) or " ", day=True)


def job_posting(page):
    """The JobPosting data that a job page carries for search engines."""
    for raw in re.findall(r"<script\b[^>]*application/ld\+json[^>]*>(.*?)</script>", page, re.S):
        try:
            d = json.loads(raw, strict=False)
        except ValueError:
            continue
        for x in (d if isinstance(d, list) else d.get("@graph", [d]) if isinstance(d, dict) else []):
            if isinstance(x, dict) and "JobPosting" in str(x.get("@type")): return x
    return {}


def places(x):
    out = []
    for p in x if isinstance(x, list) else [x]:
        a = p.get("address") if isinstance(p, dict) else None
        if isinstance(a, dict): out.append(", ".join(str(v) for v in (a.get("addressLocality"), a.get("addressRegion"), a.get("addressCountry")) if v and isinstance(v, str)))
    return "; ".join(o for o in out if o)


# Read about once an hour; Greenhouse, Lever and Ashby are read every time.
HOURLY = {"workday", "feed", "oracle", "eightfold", "google", "workable", "rippling", "bamboohr", "icims", "jazzhr", "successfactors", "jobvite", "avature", "phenom", "sitemap", "taleo", "hibob"}

PLATFORMS = dict(oracle=oracle, eightfold=eightfold, google=google, workable=workable, rippling=rippling, bamboohr=bamboohr, icims=icims, jazzhr=jazzhr, successfactors=successfactors, jobvite=jobvite, avature=avature, phenom=phenom, sitemap=sitemap, taleo=taleo, hibob=hibob, feed=feed, greenhouse=greenhouse, lever=lever, ashby=ashby, smartrecruiters=smartrecruiters, workday=workday)


def describe(b, f):
    """Fetch one job's description, for systems that leave it out of the list."""
    try:
        if b["platform"] == "greenhouse":
            return plain(get(f"https://boards-api.greenhouse.io/v1/boards/{b['slug']}/jobs/{f['id']}").get("content"))
        if b["platform"] == "workday":
            return plain(get(workday_urls(b["slug"])[0] + f["id"])["jobPostingInfo"].get("jobDescription"))
        if b["platform"] == "oracle":
            host, site = b["slug"].split("/", 1)
            d = get(oracle_url(host, "recruitingCEJobRequisitionDetails", "all", f'ById;Id="{f["id"]}",siteNumber={site}'))["items"]
            return plain(". ".join(str(d[0].get(x) or "") for x in ("ExternalDescriptionStr", "ExternalQualificationsStr", "ExternalResponsibilitiesStr", "CorporateDescriptionStr"))) if d else ""
        if b["platform"] == "eightfold":
            host, domain = b["slug"].split("/", 1)
            return plain(get(f"https://{host}/api/pcsx/position_details?domain={domain}&position_id={f['id']}")["data"].get("jobDescription"))
        if b["platform"] == "bamboohr":
            d = get(f"https://{b['slug']}.bamboohr.com/careers/{f['id']}/detail")["result"]["jobOpening"]
            f["posted"], f["pay"] = ts(d.get("datePosted")), d.get("compensation") or ""
            return plain(d.get("description"))
        if b["platform"] == "rippling":
            d = get(f"https://api.rippling.com/platform/api/ats/v1/board/{b['slug']}/jobs/{f['id']}")
            f["posted"] = ts(d.get("createdOn"))
            text = d.get("description") or ""
            return plain(" ".join(str(x) for x in text.values()) if isinstance(text, dict) else text)
        if b["platform"] == "sitemap": return own_page(b, f)
        if b["platform"] == "feed":
            page = re.sub(r"(?s)<(script|style|nav|header|footer|form)\b.*?</\1>", " ", get(f["url"], raw_text=True))
            body = re.search(r"(?s)<main\b[^>]*>(.*?)</main>", page)
            return plain(body[1] if body else page)[:40000]
        if b["platform"] == "successfactors":
            page = re.sub(r"(?s)<(script|style).*?</\1>", " ", get(f["url"], raw_text=True))
            when = re.search(r'itemprop="datePosted"[^>]*content="([^"]+)"', page)
            if f["posted"] is None and when: f["posted"] = day(when[1])
            body = re.search(r'<(?!meta)\w+\b[^>]*itemprop="description"[^>]*>', page)
            return plain(page[body.end():body.end() + 40000] if body else page)
        if b["platform"] in ("icims", "jazzhr", "avature", "phenom", "taleo"):
            page = get(f["url"] + ("?in_iframe=1" if b["platform"] == "icims" else ""), raw_text=True)
            d = job_posting(page)
            f["posted"] = f["posted"] or ts(d.get("datePosted"))
            if not f["loc"]: f["loc"] = places(d.get("jobLocation"))
            return plain(d.get("description")) or plain(re.sub(r"(?s)<(script|style).*?</\1>", " ", page))
    except Exception:
        return None


def scan_board(b):
    try:
        found = []
        for f in PLATFORMS[b["platform"]](b["slug"]):
            f["role"], hint = classify(f["title"]), None
            if not f["role"]: hint = wider(f["title"])
            f["hint"] = hint
            f["lab"] = f.get("lab_is") or science.area(f["title"])
            f["lab_hint"] = None if f["lab"] else science.broader(f["title"])
            if not (f["role"] or hint or f["lab"] or f["lab_hint"]): continue
            found.append(f)
        return b, found, None
    except urllib.error.HTTPError as e:
        return b, [], f"HTTP {e.code}"
    except NotReached:
        return b, [], "not reached"
    except Exception as e:
        return b, [], f"{type(e).__name__}: {e}"[:120]


# ---------- companies ----------
LINKS = {
    "greenhouse": r"(?:boards|job-boards)\.greenhouse\.io/(?:embed/job_(?:app|board)\?for=)?([\w-]+)",
    "lever": r"jobs\.lever\.co/([\w.%-]+)",
    "ashby": r"jobs\.ashbyhq\.com/([^/?#]+)",
    "smartrecruiters": r"(?:jobs|careers)\.smartrecruiters\.com/([\w-]+)",
    "workday": r"([\w-]+\.wd\d+\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?[\w-]+|wd\d+\.myworkdaysite\.com/(?:[a-z]{2}-[A-Z]{2}/)?recruiting/[\w-]+/[\w-]+)",
    "oracle": r"([\w.-]+\.oraclecloud\d*\.com/hcmUI/CandidateExperience/[\w-]+/sites/[\w-]+)",
    "workable": r"apply\.workable\.com/(?!api/|j/)([\w-]+)",
    "rippling": r"ats\.rippling\.com/(?:[a-z]{2}-[A-Z]{2}/)?(?:embed/)?([\w-]+)",
    "bamboohr": r"//([\w-]+)\.bamboohr\.com",
    "jazzhr": r"//([\w-]+)\.applytojob\.com",
    "icims": r"//([\w-]+\.icims\.com)",
    "eightfold": r"//([\w-]+)\.eightfold\.ai",
    "avature": r"//((?:[\w-]+\.avature\.net|apply\.deloitte\.com|careers\.bain\.com|careers\.twosigma\.com|jobs\.ea\.com)/[^?#]*?)/(?:JobDetail|FolderDetail|SearchJobs|OpenRoles)",
    "phenom": r"//([\w.-]+/(?:global|us)/en)/(?:job|search)",
    "taleo": r"//([\w-]+\.taleo\.net/careersection/[^/?#]+)",
    "hibob": r"//([\w-]+)\.careers\.hibob\.com",
    "jobvite": r"jobs\.jobvite\.com/(?:careers/)?([\w-]+)",
    "successfactors": r"//([\w.-]+(?:/[\w-]+)?)/job/[^/?#]+/\d{6,}/?(?:[?#].*)?$",
}


def parse_link(url):
    for platform, rx in LINKS.items():
        m = re.search(rx, url)
        if not m: continue
        slug = re.sub(r"/hcmUI/CandidateExperience/[\w-]+/sites/", "/", re.sub(r"/[a-z]{2}-[A-Z]{2}/", "/", m[1]))
        if platform == "eightfold": slug = f"{slug}.eightfold.ai/{slug}.com"
        return platform, slug
    return None


EDU = re.compile(r"\b(universit(y|ies)|college|institute of technology|school of medicine)\b", re.I)
NOT_EDU = re.compile(r"\bcollege of (obstet|radiol|cardio|surgeons|physicians|american)|american college of|association|foundation|investment|college board|test prep|university health network", re.I)


def sector(company):
    return "education" if EDU.search(company) and not NOT_EDU.search(company) else ""


def load_boards(cfg):
    bad = re.compile(r"\b(%s)\b" % "|".join(map(re.escape, cfg["exclude_company_words"])), re.I)
    rows, seen = [], set()
    for name in ("companies.csv", "companies_extra.csv"):
        if not (ROOT / name).exists(): continue
        with open(ROOT / name, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                key = (r["platform"], r["slug"].lower())
                if key not in seen: rows.append(r)
                seen.add(key)
    rows += [dict(platform="feed", slug=s, company=FEEDS[s][1]) for s in cfg.get("job_sites", FEEDS) if s in FEEDS]
    LAB_BOARDS.update(r["slug"] for r in rows if science.EMPLOYER.search(r["company"]))
    return [r for r in rows if r["platform"] in PLATFORMS and r["platform"] not in cfg["platforms_off"] and not bad.search(r["company"])]


def too_old(f, posted, cfg, now):
    """Internships and lab jobs stay open longer than data jobs, so they are kept longer."""
    if f.get("deadline"): return now > f["deadline"] + DAY
    days = cfg.get("lab_max_age_days", 60) if f.get("lab") or f.get("lab_hint") else cfg["max_age_days"]
    return bool(posted) and now - posted > days * DAY


def add(url, name=None):
    hit = parse_link(url)
    if not hit:
        sys.exit("That link isn't from a hiring system this tool can read. Open any job on the company's site, click Apply, and use the address you land on.")
    with open(ROOT / "companies.csv", newline="", encoding="utf-8") as f:
        if any((r["platform"], r["slug"].lower()) == (hit[0], hit[1].lower()) for r in csv.DictReader(f)):
            sys.exit("Already on your list.")
    with open(ROOT / "companies.csv", "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow([hit[0], hit[1], name or hit[1], sector(name or "")])
    print("Added", name or hit[1], "on", hit[0])


def read_descriptions(state, results, cfg, now, pool):
    """Get descriptions for new jobs only, and drop wider roles that turn out not to be data work."""
    skip = re.compile(r"\b(%s)\b" % "|".join(map(re.escape, cfg["exclude_title_words"])), re.I)
    agency = re.compile(r"\b(%s)\b" % "|".join(map(re.escape, cfg["exclude_company_words"])), re.I)
    ruled_out, lab_out, todo = state.setdefault("ruled_out", {}), state.setdefault("lab_ruled_out", {}), []
    for b, found, err in results:
        keep = []
        for f in found:
            k = f"{b['platform']}:{b['slug']}:{f['id']}"
            old = state["jobs"].get(k)
            if k in ruled_out:
                ruled_out[k] = now
                f["hint"] = None
            if k in lab_out:
                lab_out[k] = now
                f["lab_hint"] = None
            if skip.search(f["title"]): f["role"] = f["hint"] = None
            if not (f["role"] or f["hint"] or f["lab"] or f["lab_hint"]): continue
            if agency.search(f.get("company", "")): continue
            stale = too_old(f, f["posted"], cfg, now)
            if stale and not old and not (f["role"] or f["lab"]): continue
            keep.append(f)
            # A job already on the page is read again only if a section it might belong in hasn't been settled.
            settled = old and old.get("visa") and (old.get("lab") or old.get("lab_read") or not (f["lab"] or f["lab_hint"]))
            if f["text"] is None and not stale and not settled: todo.append((b, f))
        found[:] = keep
    # Clear data jobs first, then the wider roles. Whatever is over the limit waits for the next scan.
    todo.sort(key=lambda x: (not (x[1]["role"] or x[1]["lab"]), -(x[1]["posted"] or 0)))
    batch = todo[:cfg["max_descriptions_per_scan"]]
    for (b, f), text in zip(batch, pool.map(lambda x: describe(*x), batch)):
        f["text"] = text
    unread = sum(1 for _, f in batch if f["text"] is None)
    for b, found, err in results:
        keep = []
        for f in found:
            k = f"{b['platform']}:{b['slug']}:{f['id']}"
            old = state["jobs"].get(k)
            if f["hint"]:
                if old and old.get("role"):
                    f["role"] = old["role"]
                elif f["text"] is not None:
                    if data_kinds(f["title"] + " " + f["text"]) >= f["hint"][1]: f["role"] = f["hint"][0]
                    else: ruled_out[k] = now
            if f["lab_hint"]:
                if old and old.get("lab"):
                    f["lab"] = old["lab"]
                elif f["text"] is not None:
                    if science.lab_kinds(f["title"] + " " + f["text"]) >= 2: f["lab"] = f["lab_hint"]
                    else: lab_out[k] = now
            if not (f["role"] or f["lab"]): continue
            if f["text"] is not None:
                f["lab_read"], f["needs"] = True, (science.needs(f["title"], f["text"]) if f["lab"] else "")
                if f.get("kind") == "PhD position" and f["needs"] == "phd": f["needs"] = ""
                if f["lab"]: f["fit"], f["welcome"] = science.fit(f["title"] + " " + f["text"]), bool(science.OPEN.search(f["text"]))
            # Some systems only give the posting date on the job page, so wait until that has been read.
            if f.get("undated") and f["text"] is None and k not in state["jobs"]: continue
            f["visa"] = f.get("visa_hint") or (visa_says(f["text"]) if f["text"] is not None else "")
            f["text"] = None
            keep.append(f)
        found[:] = keep
    for seen in (ruled_out, lab_out):
        for k in [k for k, t in seen.items() if now - t > 30 * DAY]: del seen[k]
    return len(todo) - len(batch) + unread


# ---------- the government's H-1B filing record ----------
class Sponsors:
    def __init__(self, path):
        self.rows, self.cache, self.first = {}, {}, {}
        if path.exists():
            with open(path, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f): self.rows[r["key"]] = r
            for k in self.rows: self.first.setdefault(k.split()[0], []).append(k)
        self.joined = {}                                  # "akunacapital" finds "akuna capital"
        for k in self.rows:
            if " " in k: self.joined.setdefault(k.replace(" ", ""), k)
        self.period = next(iter(self.rows.values()))["period"] if self.rows else ""

    def find(self, company):
        """{name, n, data, sure}. sure is False when only the start of the name matches."""
        if company not in self.cache:
            key, hit, sure = norm(company), None, True
            key = key if key in self.rows or len(key) < 7 else self.joined.get(key.replace(" ", ""), key)
            hit = self.rows.get(key)
            if len(key) >= 4:
                # Big firms often file under a longer name: a few filings as "Deloitte", thousands as "Deloitte Consulting".
                near = max((self.rows[k] for k in self.first.get(key.split()[0], []) if k.startswith(key + " ")), key=lambda r: int(r["filings"]), default=None)
                if near and (not hit or int(near["filings"]) > 10 * int(hit["filings"])): hit, sure = near, False
            self.cache[company] = dict(name=hit["legal_name"], n=int(hit["filings"]), data=int(hit["data_filings"]), sure=sure) if hit else None
        return self.cache[company]


def funding(path):
    """{name: {a: dollars raised, d: month, s: rough stage}} from funding.csv, for raises in the last two years."""
    out = {}
    if path.exists():
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                when = ts(r["date"])
                if not when or time.time() - when > 730 * DAY or len(r["key"]) < 4: continue
                a = int(r["amount"])
                stage = "Pre-seed" if a < 1.5e6 else "Seed" if a < 6e6 else "Series A" if a < 25e6 else "Series B" if a < 60e6 else "Series C or later"
                out[r["key"]] = dict(a=a, d=datetime.fromtimestamp(when, timezone.utc).strftime("%b %Y"), s=stage)
    return out


# ---------- merge results with what we already knew ----------
def merge(state, results, cfg, now):
    """Update state in place. Returns the jobs that appeared since the last scan."""
    skip = re.compile(r"\b(%s)\b" % "|".join(map(re.escape, cfg["exclude_title_words"])), re.I)
    jobs, boards, fresh = state["jobs"], state["boards"], []
    twins = {}
    for k, j in jobs.items():
        key = (j["company"], j["title"].lower(), j["loc"].lower())
        twins[key] = min(twins.get(key, now), j["posted"] or j["first_seen"])
    for b, found, err in results:
        bk = f"{b['platform']}:{b['slug']}"
        info = boards.setdefault(bk, {})
        info["error"], info["tried"] = err, now
        info["sector"] = b.get("sector") or ""
        if err:
            if err not in ("HTTP 429", "not reached"): info["fails"] = info.get("fails", 0) + 1
            continue
        known_board = now - info.get("ok", 0) < DAY
        info.update(ok=now, fails=0)
        for f in found:
            role = None if skip.search(f["title"]) else f["role"]
            if not (role or f.get("lab")): continue
            k = f"{bk}:{f['id']}"
            old = jobs.get(k)
            if old:
                old.update(last_seen=now, pay=f["pay"] or old["pay"], url=f["url"])
                if not f.get("rough"): old.update(title=f["title"], loc=f["loc"] or old["loc"])
                old["visa"] = f.get("visa") or old.get("visa", "")
                if role and not old.get("role"): old["role"] = role
                if f.get("lab"): old["lab"] = f["lab"]
                if f.get("lab_read"): old.update(lab_read=True, needs=f.get("needs", ""), fit=f.get("fit"), welcome=f.get("welcome", False))
                if f.get("deadline"): old["deadline"] = f["deadline"]
                continue
            posted, exact = f["posted"], f["exact"]
            # We saw this board before and the job was not there, so it went live since then.
            if f.get("undated") and posted is None and not known_board: posted = now - 30 * DAY
            recent = 30 * HOUR if f.get("day") else HOUR       # some systems give the day only
            if known_board and not exact and (b["platform"] == "lever" or posted is None or now - posted < recent):
                posted, exact = now, True
            company = f.get("company") or b["company"]
            earlier = twins.get((company, f["title"].lower(), f["loc"].lower()))
            j = dict(company=company, via=f.get("via", ""), sector=f.get("sector", ""), title=f["title"], loc=f["loc"], url=f["url"], pay=f["pay"], remote=f["remote"], role=role, lab=f.get("lab"), lab_read=f.get("lab_read", False), needs=f.get("needs", ""), fit=f.get("fit"), welcome=f.get("welcome", False), deadline=f.get("deadline"), kind=f.get("kind", ""), visa=f.get("visa", ""),
                     level=level(f["title"]), region=f.get("region", region(f["loc"])), posted=posted, exact=exact, first_seen=now, last_seen=now,
                     repost=bool(earlier and (posted or now) - earlier > 7 * DAY))
            jobs[k] = j
            if known_board: fresh.append(j)
    for k in [k for k, j in jobs.items() if now - j["last_seen"] > 90 * DAY]:
        del jobs[k]
    return fresh


def is_open(k, j, boards, now):
    platform, slug = k.split(":")[:2]
    info = boards.get(f"{platform}:{slug}", {})
    ok = info.get("ok") or info.get("before", 0)
    if now - ok > 2 * DAY: return False               # board unreachable for two days
    grace = {"workday": DAY, "feed": 3 * DAY, "eightfold": 7 * DAY, "oracle": 7 * DAY, "icims": 2 * DAY}.get(platform, 0)        # Workday search results wobble between scans
    return j["last_seen"] >= ok - grace


def write_site(state, cfg, now, scanned, sponsors=None):
    sponsors = sponsors or Sponsors(ROOT / "sponsors.csv")
    out, funded = [], funding(ROOT / "funding.csv")
    # After a rules change every board is read afresh. Until that works, its jobs are judged by the last good read.
    before = {}
    for k, j in state["jobs"].items():
        bk = ":".join(k.split(":")[:2])
        before[bk] = max(before.get(bk, 0), j["last_seen"])
    for bk, info in state["boards"].items():
        if info.get("ok"): info.pop("before", None)
        elif bk in before: info["before"] = max(before[bk], info.get("before", 0))
    for k, j in state["jobs"].items():
        when = j["posted"] or j["first_seen"]
        if is_open(k, j, state["boards"], now) and not too_old(j, when, cfg, now):
            out.append({**{x: j[x] for x in ("company", "title", "loc", "url", "pay", "remote", "role", "level", "region", "exact", "repost")}, "id": k, "t": min(when, now), "lab": j.get("lab"), "needs": j.get("needs", ""), "fit": j.get("fit"), "welcome": j.get("welcome", False), "deadline": j.get("deadline"), "kind": j.get("kind", ""), "visa": j.get("visa", ""),
                        "via": j.get("via", ""), "sector": j.get("sector") or state["boards"].get(":".join(k.split(":")[:2]), {}).get("sector", ""), "h1b": sponsors.find(j["company"]), **({"fund": funded[norm(j["company"])]} if norm(j["company"]) in funded else {})})
    # The same job on a company's own board beats the copy from a job site.
    own = {(norm(j["company"]), j["title"].lower()) for j in out if not j["via"]}
    out = [j for j in out if not j["via"] or (norm(j["company"]), j["title"].lower()) not in own]
    out.sort(key=lambda j: -(j["t"] - (0 if j["exact"] else DAY // 2)))  # day-only times rank below exact ones
    # One opening posted on two of an employer's sites, or twice on one ("JR00118357" and "JR00118357-2"), is shown once.
    once, kept = set(), []
    for j in out:
        req = re.search(r"_([A-Za-z]{0,5}-?\d{4,}\w*?)(?:-\d{1,2})?$", j["url"].split("?")[0]) if "myworkday" in j["url"] else None
        key = (j["company"], j["title"].lower(), req[1].lower()) if req else None
        if key in once: continue
        if key: once.add(key)
        kept.append(j)
    out = kept
    meta = dict(updated=now, companies=sum(1 for b in state["boards"].values() if now - (b.get("ok") or b.get("before", 0)) < 2 * DAY), max_age=cfg["max_age_days"], h1b_period=sponsors.period, funded=bool(funded))
    SITE.mkdir(exist_ok=True)
    shutil.copy(ROOT / "index.html", SITE / "index.html")
    (SITE / ".nojekyll").touch()
    lab = [{**{x: v for x, v in j.items() if x != "lab"}, "role": j["lab"], "level": j["kind"] or science.level(j["title"], j["level"]), "places": science.places(j["loc"], j["region"])} for j in out if j["lab"]]
    for j in lab:
        if j["level"] == "Postdoc": j["needs"] = "phd"
        if j["level"] == "Postdoc" and j["role"] == "PhD positions": j["role"] = "Research & lab"
    data = [{x: v for x, v in j.items() if x not in ("lab", "needs", "fit", "welcome", "deadline", "kind")} for j in out if j["role"] and now - j["t"] <= cfg["max_age_days"] * DAY]
    if (ROOT / "signin.js").exists(): shutil.copy(ROOT / "signin.js", SITE / "signin.js")
    for name, var, jobs in (("jobs.js", "RADAR", data), ("lab.js", "LAB", lab)):
        text = json.dumps(dict(meta=meta, jobs=jobs), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        (SITE / name).write_text(f"window.{var}={text};", encoding="utf-8")
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(STATE)
    return data, lab


def alert(fresh, cfg, now):
    topic = os.environ.get("NTFY_TOPIC")
    hits = [j for j in fresh if j["role"] in cfg["alert_roles"] and not j["repost"] and (j["region"] != "other" or not cfg["alert_us_only"])
            and now - (j["posted"] or now) < cfg["alert_max_age_hours"] * HOUR
            and not (cfg["alert_skip_no_sponsorship"] and j["visa"] in ("no", "citizen"))]
    if not topic or not hits: return
    text = "\n".join(f"{j['company']}: {j['title']} ({j['loc'] or 'location not given'})\n{j['url']}" for j in hits[:10])
    if len(hits) > 10: text += f"\n+{len(hits) - 10} more on your page"
    body = dict(topic=topic, title=f"{len(hits)} new data job{'s' * (len(hits) > 1)}", message=text)
    if len(hits) == 1: body["click"] = hits[0]["url"]
    try:
        get("https://ntfy.sh", body)
    except Exception as e:
        print("Alert not sent:", e)


def main():
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    boards, now, t0 = load_boards(cfg), int(time.time()), time.time()
    testing = "--test" in sys.argv
    if testing:
        only = [a for a in sys.argv if a in PLATFORMS]
        if only: boards = [b for b in boards if b["platform"] in only]
        n = Counter()
        boards = [b for b in boards if not n.update([b["platform"]]) and n[b["platform"]] <= 5]
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() and not testing else dict(boards={}, jobs={})
    if state.get("rules") != RULES:
        state.update(rules=RULES, boards={k: {**{x: v[x] for x in ("fails", "tried") if x in v}, "before": v.get("ok") or v.get("before", 0)} for k, v in state["boards"].items()})
    active = {f"{b['platform']}:{b['slug']}" for b in boards}
    state["boards"] = {k: v for k, v in state["boards"].items() if k in active}
    info = lambda b: state["boards"].get(f"{b['platform']}:{b['slug']}", {})
    boards = [b for b in boards if b["platform"] not in HOURLY or now - info(b).get("ok", 0) >= cfg["workday_every_minutes"] * 60]
    # A board that keeps failing is retried about once a day instead of every scan.
    boards = [b for b in boards if info(b).get("fails", 0) < 5 or now - info(b).get("tried", 0) > 20 * HOUR]
    boards.sort(key=lambda b: info(b).get("ok", 0))    # whoever waited longest goes first
    time_limit(cfg.get("scan_minutes", 12))
    results = Lanes(label="" if testing else "boards checked").map(scan_board, boards)
    time_limit(cfg.get("description_minutes", 6))
    if not testing: print("Reading job descriptions", flush=True)
    waiting = 0 if testing else read_descriptions(state, results, cfg, now, Lanes(label="descriptions read"))
    time_limit(None)
    good = sum(1 for r in results if not r[2])
    if testing:
        for b, found, err in results:
            print(f"{b['platform']:16}{b['company'][:28]:30}", err or f"{sum(1 for f in found if f['role'])} data roles, {sum(1 for f in found if f['hint'])} wider roles to check, {sum(1 for f in found if f['lab'] or f['lab_hint'])} lab roles")
    if not good:
        sys.exit("No company board could be reached. Check the internet connection. Nothing was changed.")
    if testing: return
    fresh = merge(state, results, cfg, now)
    out, lab = write_site(state, cfg, now, len(results))
    alert(fresh, cfg, now)
    print(f"{good}/{len(results)} boards read in {time.time() - t0:.0f}s. {len(fresh)} new since last scan. {len(out)} open data jobs and {len(lab)} lab and life science jobs on the page: {SITE / 'index.html'}")
    if waiting: print(f"{waiting} job descriptions are left for the next scan.")
    if not (ROOT / "sponsors.csv").exists(): print("No government H-1B record yet. See 'Visa sponsorship' in README.md.")
    trouble = Counter((r[0]["platform"], r[2]) for r in results if r[2])
    print("Problems:", ", ".join(f"{p} {e} x{n}" for (p, e), n in trouble.most_common(10)) or "none")
    late = sum(n for (_, e), n in trouble.items() if e in ("HTTP 429", "not reached"))
    if late: print(f"{late} boards weren't reached in time. They go first next time you run this.")


if __name__ == "__main__":
    if "--add" in sys.argv:
        args = sys.argv[sys.argv.index("--add") + 1:]
        add(*args[:2]) if args else sys.exit("Usage: python3 scan.py --add URL \"Company Name\"")
    else:
        main()