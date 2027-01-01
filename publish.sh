#!/bin/bash
# Puts the radar on GitHub, or sends your latest changes there. Run it again after any change:  bash publish.sh
# Only the files named below are uploaded. Nothing else in this folder is.
set -e
cd "$(dirname "$0")"
NAME="${1:-data-jobs-radar}"
FILES="README.md scan.py science.py discover.py funding.py sponsors.py index.html signin.js config.json companies.csv companies_extra.csv candidates.txt boards_to_try.csv sponsors.csv funding.csv publish.sh .gitignore .github/workflows/scan.yml"
stop() { echo; echo "Stopped: $1"; exit 1; }

command -v git >/dev/null || stop "git is missing. Run: xcode-select --install"
command -v gh >/dev/null || stop "GitHub's command line tool is missing. Run: brew install gh"
gh auth status >/dev/null 2>&1 || stop "you are not signed in to GitHub. Run: gh auth login --web --git-protocol https --scopes workflow"
if [ -f scan.yml ]; then mkdir -p .github/workflows; mv scan.yml .github/workflows/scan.yml; fi
[ -f .github/workflows/scan.yml ] || stop "scan.yml is missing. Put it in this folder and run this again."
for f in scan.py science.py sponsors.py index.html config.json companies.csv; do [ -f "$f" ] || stop "$f is missing from this folder."; done
touch .gitignore
for x in site/ gov/ __pycache__/ .DS_Store; do grep -qxF "$x" .gitignore || echo "$x" >> .gitignore; done

[ "$(git rev-parse --show-toplevel 2>/dev/null)" = "$(pwd -P)" ] || git init -q
git config user.name "jobs-radar"
git config user.email "jobs-radar@localhost"          # your own email stays out of the public history
gh auth setup-git
git symbolic-ref HEAD refs/heads/main
for f in $FILES; do if [ -f "$f" ]; then git add -f "$f"; fi; done
OTHERS="$(git ls-files | grep -vxF "$(printf '%s\n' $FILES)" || true)"
[ -z "$OTHERS" ] || stop "these files would be made public too, and they are not part of the radar: $OTHERS"
git diff --cached --quiet 2>/dev/null || git commit -qm "Update the radar"

USER_NAME="$(gh api user -q .login)"
REPO="$USER_NAME/$NAME"
URL="https://github.com/$REPO.git"
NEW=""
if ! git remote get-url origin >/dev/null 2>&1; then
  if gh repo view "$REPO" >/dev/null 2>&1; then stop "you already have a repository called $NAME. Choose another name: bash publish.sh my-jobs-radar"; fi
  echo "This creates a PUBLIC repository, $REPO, with these files:"
  git ls-files | sed 's/^/  /'
  printf "Type yes to go ahead: "; read -r ANSWER
  [ "$ANSWER" = "yes" ] || stop "nothing was uploaded."
  gh repo create "$REPO" --public >/dev/null
  git remote add origin "$URL"
  NEW=1
else
  URL="$(git config --get remote.origin.url)"
  REPO="$(echo "$URL" | sed -E 's#^.*github\.com[:/]##; s#\.git$##')"
fi
git push -q -u origin main
echo "Files uploaded."

# The first time, send the results you already have, so the history of what was seen carries over.
if ! git ls-remote --exit-code origin site >/dev/null 2>&1 && [ -f site/state.json ]; then
  T="$(mktemp -d)"
  for f in index.html signin.js jobs.js lab.js state.json .nojekyll; do if [ -f "site/$f" ]; then cp "site/$f" "$T/"; fi; done
  ( cd "$T"; git init -q; git symbolic-ref HEAD refs/heads/site; git config user.name "jobs-radar"; git config user.email "jobs-radar@localhost"
    git add -A; git commit -qm "First results"; git push -q "$URL" site )
  rm -rf "$T"
  echo "Your current results uploaded."
fi

# Put changes to the page itself online now, without waiting for a scan.
T="$(mktemp -d)"
if git clone -q --depth 1 -b site "$URL" "$T/page" 2>/dev/null; then
  for f in index.html signin.js; do if [ -f "$f" ]; then cp "$f" "$T/page/"; fi; done
  ( cd "$T/page"; git config user.name "jobs-radar"; git config user.email "jobs-radar@localhost"; git add -A
    if ! git diff --cached --quiet; then git commit -qm "Update the page"; git push -q origin site; echo "Page updated. It goes live in a minute or two."; fi )
fi
rm -rf "$T"

PAGE="$(gh api "repos/$REPO/pages" -q .html_url 2>/dev/null)" || PAGE=""
if [ -z "$PAGE" ]; then
  PAGE="$(gh api -X POST "repos/$REPO/pages" -f "source[branch]=site" -f "source[path]=/" -q .html_url 2>/dev/null)" || PAGE=""
fi
OK=""
for i in 1 2 3 4 5 6; do if gh workflow run scan.yml -R "$REPO" >/dev/null 2>&1; then OK=1; break; fi; sleep "${WAIT:-5}"; done
echo
if [ -n "$OK" ]; then echo "A scan has started on GitHub. Watch it at https://github.com/$REPO/actions"
else echo "The scan didn't start by itself. Open https://github.com/$REPO/actions, choose Scan job boards, and press Run workflow."; fi
if [ -n "$PAGE" ]; then echo "Your page: $PAGE  (the first time, allow a few minutes)"
else echo "The page isn't on yet. Open https://github.com/$REPO/settings/pages, choose Deploy from a branch, pick site and / (root), and save."; fi