#!/usr/bin/env python3
"""Build the published site in _site/.

    python3 tools/build.py                               the real site
    python3 tools/build.py --site http://localhost:8888  saves to a test website
    python3 tools/build.py --submissions list.json       adds review copies (GitHub only)

Makes activities.json, the list KidsZone reads, from every activity.json.
Nobody edits that list by hand.
"""
import argparse
import html
import json
import shutil
import sys
import tempfile
from pathlib import Path

from check import AGES, ROOT, SHARED, activity_folders, check_activity
from submission import check_submission, git, listed_submitters

SITE = "https://braveprojects.org"

HOME = """<!DOCTYPE html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>KidsZone activities</title>
<style>body{max-width:32rem;margin:4rem auto;padding:0 1rem;font:18px/1.5 system-ui,sans-serif}</style>
<h1>KidsZone activities</h1>
<p>These activities are part of <a href="https://braveprojects.org/kids-zone/">KidsZone at The B.R.A.V.E. Project</a>.</p>
</html>
"""


def locked(page, site, review=False):
    """The page with rules put before everything else in it, which browsers obey
    whatever the page says: load only from here, send only to the website."""
    rules = "; ".join((
        "default-src 'none'",
        "script-src 'self' 'unsafe-inline'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data: blob:",
        "media-src 'self' data: blob:",
        "font-src 'self' data:",
        f"connect-src {site}",
        "form-action 'none'",
        "base-uri 'none'",
    ))
    start = f'<!DOCTYPE html><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{html.escape(rules)}">'
    if review:
        start += '<meta name="robots" content="noindex">'
    return start + "\n" + page


def add_activity(folder, out, site, review=False):
    target = out / "activities" / folder.name
    shutil.copytree(folder, target, ignore=shutil.ignore_patterns(".*", "Thumbs.db"))
    page = target / "index.html"
    page.write_text(locked(page.read_text(encoding="utf-8-sig"), site, review), encoding="utf-8")


def add_shared(root, out, site):
    out.mkdir(parents=True, exist_ok=True)
    script = (root / SHARED).read_text(encoding="utf-8")
    if script.count(f"'{SITE}'") != 1:
        raise SystemExit(f"{SHARED} must name {SITE} exactly once.")
    (out / SHARED).write_text(script.replace(f"'{SITE}'", f"'{site}'"), encoding="utf-8")
    shutil.copytree(root / "fonts", out / "fonts")


def listing(folder):
    details = json.loads((folder / "activity.json").read_text(encoding="utf-8-sig"))
    entry = {"id": folder.name, **details, "url": f"activities/{folder.name}/"}
    if "image" in details:
        entry["image"] = f"activities/{folder.name}/{details['image']}"
    return entry


def build(out, site=SITE, root=ROOT):
    """The real site. Stops if any activity breaks a rule, so the last good site stays online."""
    out, root = Path(out), Path(root)
    if out.exists():
        shutil.rmtree(out)
    add_shared(root, out, site)
    entries = []
    for folder in activity_folders(root):
        problems = check_activity(folder, root)
        if problems:
            raise SystemExit(f"{folder.name} breaks a rule, so nothing was published:\n" + "\n".join(problems))
        add_activity(folder, out, site)
        entries.append(listing(folder))
    entries.sort(key=lambda one: (AGES.index(one["age"]), one["title"].lower()))
    (out / "activities.json").write_text(json.dumps({"activities": entries}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "index.html").write_text(HOME, encoding="utf-8")
    return entries


def add_review(out, number, head, root=ROOT):
    """A copy of one submission to try before approving it, or why there is none."""
    out, root = Path(out), Path(root)
    with tempfile.TemporaryDirectory() as folder:
        activity, problems = check_submission(git("rev-parse", "HEAD", repo=root).decode().strip(), head, folder, root)
        if problems:
            return f"{len(problems)} problem(s), no review copy"
        review = out / "review" / f"{int(number)}-{head[:7]}"
        add_shared(root, review, SITE)
        add_activity(Path(folder) / "activities" / activity, review, SITE, review=True)
    return f"{review.relative_to(out)}/activities/{activity}/"


def main():
    options = argparse.ArgumentParser(description="Build the KidsZone activities site.")
    options.add_argument("--out", default=str(ROOT / "_site"))
    options.add_argument("--site", default=SITE)
    options.add_argument("--submissions", help="open pull requests, from `gh pr list --json number,headRefOid,author`")
    options = options.parse_args()

    for entry in build(options.out, options.site.rstrip("/")):
        print(f"{entry['age']}: {entry['title']}")
    if options.submissions:
        submitters = listed_submitters()
        for one in json.loads(Path(options.submissions).read_text(encoding="utf-8")):
            name = f"Submission {int(one['number'])}"
            if one["author"]["login"].lower() not in submitters:
                print(f"{name}: not from a listed submitter, skipped")
                continue
            try:
                git("fetch", "--no-tags", "--quiet", "origin", one["headRefOid"])
                print(f"{name}: {add_review(options.out, one['number'], one['headRefOid'])}")
            except Exception as problem:  # One bad submission must not stop the site.
                print(f"{name}: could not be read, skipped ({type(problem).__name__})")


if __name__ == "__main__":
    sys.exit(main())
