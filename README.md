# Data Jobs Radar

Reads company career boards directly (Greenhouse, Lever, Ashby, Workday, Oracle, iCIMS, Workable, JazzHR, Rippling, BambooHR, SAP SuccessFactors, Jobvite, Avature, Phenom, Taleo, HiBob, Eightfold, and the own sites of Google, Cognizant, EPAM, HCLTech and Wipro), keeps data jobs, and lists them newest first. It also keeps analyst, program manager, researcher and similar roles that work with data, and shows visa sponsorship signals. No LinkedIn, no job aggregators.

## Try it on your computer

Needs Python 3.9 or newer. Nothing to install.

    python3 scan.py --test     # quick check, 5 companies per system
    python3 scan.py            # full scan, takes several minutes

Then open `site/index.html`. Run it again whenever you want fresh jobs.

## Run it automatically, free, on GitHub

    brew install gh
    gh auth login --web --git-protocol https --scopes workflow
    bash publish.sh

It creates a public repository, uploads the radar's own files and your latest results, turns the page on, and starts a scan. Run `bash publish.sh` again whenever you change something here, such as after `discover.py` adds companies.

Your page appears at `https://YOUR-NAME.github.io/YOUR-REPO/`. It is public, but your Applied and Hidden marks stay in your own browser.

Scans are scheduled every hour, because a full one takes up to half an hour. GitHub sometimes starts them late, and switches schedules off in a public repository after 60 days without activity. If the page says the scanner may have stopped, turn the workflow back on in the Actions tab.

## Visa sponsorship

Each US job shows two separate things.

**What the posting says.** The tool reads the description for wording such as "we sponsor visas", "unable to sponsor" or "must be a US citizen". Jobs that rule it out are hidden by default. Wording varies, so read the posting before you rely on it.

**What the company has filed.** This comes from the US Labor Department's public H-1B records. The department blocks scripted downloads, so once a quarter:

1. Open https://www.dol.gov/agencies/eta/foreign-labor/performance in your browser.
2. In the row "LCA Programs (H-1B, H-1B1, E-3)", download the four `LCA_Disclosure_Data` files for the latest year. They are large. Skip the Appendix and Worksites files.
3. Put them in a folder called `gov` inside this folder.
4. Run `python3 sponsors.py`, then `python3 scan.py`.

This writes `sponsors.csv`. If you use GitHub, run `bash publish.sh` afterwards. The big downloads stay on your computer.

A filing (Labor Condition Application) is the step before an H-1B petition. It shows a company has tried to sponsor someone, not that the petition was approved or that this job is open to sponsorship. No filings found can also mean the company files under a different legal name.

## Wider roles

Project and program managers, analysts, forward deployed engineers and researchers are kept only when the description mentions at least two kinds of data work, such as SQL, dashboards or data pipelines. Other managers need three. Change the numbers in `WIDER` near the top of `scan.py`.

## Phone alerts (optional)

1. Install the free ntfy app and subscribe to a long, hard-to-guess topic name. Anyone who knows the name can read it.
2. In the repository, open **Settings > Secrets and variables > Actions** and add a secret called `NTFY_TOPIC` with that name.

Choose which roles alert you in `config.json`.

## Find more startups and universities

    python3 discover.py

This collects job board links from a year of Hacker News "Who is hiring?" threads, looks for the public job boards of Y Combinator startups that say they are hiring, and tries the university and research sites in `candidates.txt`. It adds only boards that really have jobs. Run it about once a month. If you use GitHub, run `bash publish.sh` afterwards.

Many universities use other hiring systems (PageUp, PeopleAdmin, Taleo), which this tool can't read. Set up email alerts on HigherEdJobs for those.

## Startup job sites

The scan also reads two sites that offer a public feed, about once an hour:

- **Hacker News**: the current "Who is hiring?" thread and Y Combinator job posts.
- **Remote OK**: remote jobs, many at startups.

These jobs say "From Hacker News" or "From Remote OK". If the same job is on the company's own board, only that one is shown. To turn a site off, add `"job_sites": ["hackernews"]` to `config.json` with only the ones you want.

Wellfound has no public feed, so it isn't included. Use its own email alerts.

## Add a company

Copy the link of any job on its career site, after you click Apply:

    python3 scan.py --add "https://jobs.lever.co/acme/123" "Acme"

`discover.py` also tries `boards_to_try.csv`, about 11,000 company boards on Greenhouse, Lever and Ashby (addresses from the MIT-licensed career-ops project), and keeps the companies hiring for data roles in the US. To run only that part: `python3 discover.py --boards`.

### Neuroscience, lab and PhD section

The page has a second tab for neuroscience and lab work: PhD positions, internships, fellowships, and research and lab jobs worldwide. The same scan fills it. The titles, topics and skills it looks for are in `science.py`; the skills list decides the "Matches" line and the best-match order. PhD and other positions with deadlines also come from the FENS job market, and stay until the deadline passes. Everything else stays on the page for 60 days (`lab_max_age_days` in `config.json`).

### Accounts

Without an account, each browser keeps its own saved, applied and hidden jobs. With one, they follow the person across devices. It uses Google's Firebase on its free plan, and works only on the GitHub address, not on the file opened from your computer.

1. Go to https://console.firebase.google.com, create a project (turn Analytics off), and add a **Web app** (the `</>` icon). Copy `apiKey`, `authDomain`, `projectId` and `appId` into `signin.js`.
2. **Authentication > Sign-in method**: turn on **Google**. **Authentication > Settings > Authorized domains**: add `YOUR-NAME.github.io`.
3. **Firestore Database > Create database**, in production mode. Open **Rules**, paste this with your own two email addresses, and publish:

```
rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {
    match /users/{uid} {
      allow read, write: if request.auth != null && request.auth.uid == uid
        && request.auth.token.email_verified
        && request.auth.token.email in ['you@gmail.com', 'partner@gmail.com'];
    }
  }
}
```

Each person can then read and change only their own list, and nobody else can save anything. As the owner of the Firebase project, you can still see the stored lists in its console.

### Early-stage startups

`funding.py` finds startups that raised money recently, from the SEC's public Form D files. Download the latest 4 to 8 zip files from https://www.sec.gov/data-research/sec-markets-data/form-d-data-sets into the `gov` folder, then run `python3 funding.py`. It writes `funding.csv`, adds the companies whose job board it finds on Ashby, Greenhouse or Lever, and gives the page a filter by size of the last raise. The stage is a guess from the amount: Form D does not name the round. Not every startup files one. Run it again every three months.

Your list is in two files: `companies.csv`, which `--add` and `discover.py` add to, and `companies_extra.csv`. The scan reads both and skips repeats.

Not covered: McKinsey, TCS and Infosys, because we found no job list a program can read. UnitedHealth, because its site rules close its job search. Amazon, Apple and Meta, because their terms rule out automated collection, and Tesla, because it has no public jobs feed that we could find. Use the job alerts on their own career sites. UKG and SmartRecruiters are left out because their robots.txt files close their job data to automated tools.

## Settings in config.json

- `exclude_company_words`: staffing agencies and job reposters to leave out.
- `exclude_title_words`: titles to skip. Internships are skipped by default.
- `max_age_days`: how long jobs stay on the page.
- `platforms_off`: SmartRecruiters is off because its robots.txt disallows automated reading. The code for it has not been tried against the live service.

Which titles count as data jobs is set by `ROLES` near the top of `scan.py`.

## What the times mean

- Greenhouse, Ashby, Google and Microsoft publish the exact posting time.
- Lever and Workday do not give a reliable one. Once the tool has scanned a company before, a new job there gets the time the scan found it. Until then you see "Today" or a number of days.
- Oracle, Workable, iCIMS, JazzHR, Rippling, BambooHR, SuccessFactors, Jobvite, Taleo, Cognizant, HCLTech and Wipro mostly give a date without the hour, so they work the same way. Bain, Deloitte, EA, EPAM and Two Sigma give no date at all: jobs already there on the first scan are marked 30 days old, and later ones get the time the scan found them.
- Greenhouse, Lever and Ashby are checked on every scan. The rest are checked about once an hour. Workday, iCIMS, SuccessFactors, Eightfold and very large Oracle sites are read through their own search, so an oddly titled job can be missed.
- "Reposted" means the same company listed the same title and place more than a week earlier. This needs history, so it gets better over time.

The starting company list was taken from the public job links in SimplifyJobs/New-Grad-Positions, SimplifyJobs/Summer2026-Internships and sample-resume/awesome-easy-apply on GitHub. Startup names come from yc-oss/api.