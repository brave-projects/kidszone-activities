#!/usr/bin/env python3
"""Check one submission (pull request).

    python3 tools/submission.py <base commit> <submitted commit> <empty folder>

Run by .github/workflows/activities.yml from BRAVE's own copy of this file.
Submitted files are read out of Git and looked at, never run. A submission may
change one activity folder and nothing else.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

from check import FILE, ID, MAX_BYTES, ROOT, check_activity, quote

MAX_FILES = 100
COMMIT = re.compile(r"[0-9a-f]{40}")


def git(*args, repo=ROOT):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def listed_submitters(root=ROOT):
    """GitHub usernames in submitters.txt, in lower case."""
    lines = (Path(root) / "submitters.txt").read_text(encoding="utf-8").splitlines()
    return {line.strip().lstrip("@").lower() for line in lines if line.strip() and not line.strip().startswith("#")}


def changed_activity(base, head, repo=ROOT):
    """The one activity a submission changes, and what is wrong with the rest."""
    problems, ids = [], set()
    changes = git("diff", "--name-only", "--no-renames", "-z", f"{base}...{head}", repo=repo).decode("utf-8", "replace").split("\0")
    for name in filter(None, changes):
        parts = name.split("/")
        if len(parts) > 2 and parts[0] == "activities":
            ids.add(parts[1])
        else:
            problems.append(f"{quote(name)}: is outside the activity folder. Undo this change, or ask BRAVE to make it.")
    if len(ids) > 1:
        problems.append("Send one activity at a time. This changes " + ", ".join(quote(one) for one in sorted(ids)[:10]) + ".")
    if not ids and not problems:
        problems.append("Nothing in the `activities` folder changed.")
    name = next(iter(ids)) if len(ids) == 1 else ""
    if name and not ID.fullmatch(name):
        problems.append(f"{quote(name)}: the folder name may only have lowercase letters, digits and single hyphens.")
        name = ""
    return name, problems


def export(head, activity, out, repo=ROOT):
    """Copy the submitted activity into a folder. Only plain, sensibly sized files are written."""
    problems, files, total = [], [], 0
    prefix = f"activities/{activity}/"
    for line in filter(None, git("ls-tree", "-r", "-l", "-z", head, "--", prefix, repo=repo).decode("utf-8", "replace").split("\0")):
        details, name = line.split("\t", 1)
        mode, _, blob, size = details.split()
        name = name[len(prefix):]
        if mode not in ("100644", "100755"):
            problems.append(f"{quote(name)}: is a link, not a file. Add the file itself.")
        elif not FILE.fullmatch(name):
            problems.append(f"{quote(name)}: file names may only have letters, digits, hyphens, underscores and dots, and may not start with a dot.")
        else:
            files.append((name, blob))
            total += int(size)
    if not files and not problems:
        problems.append(f"This removes the activity {quote(activity)}. Ask BRAVE to do that.")
    if len(files) > MAX_FILES or total > MAX_BYTES:
        problems.append(f"{quote(activity)}: has {len(files)} files, {total / 1e6:.1f} MB. Keep it under {MAX_FILES} files and {MAX_BYTES / 1e6:.0f} MB.")
    if problems:
        return problems
    for name, blob in files:
        path = Path(out) / "activities" / activity / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(git("cat-file", "blob", blob, repo=repo))
    return []


def check_submission(base, head, out, repo=ROOT):
    """The activity's id ('' when unclear) and its problems. Good files are left in `out`."""
    if not COMMIT.fullmatch(base) or not COMMIT.fullmatch(head):
        raise ValueError("Commits must be full ids.")
    activity, problems = changed_activity(base, head, repo)
    if activity:
        failed = export(head, activity, out, repo)
        problems += failed or check_activity(Path(out) / "activities" / activity, repo)
    return activity, problems


def main():
    base, head, out = sys.argv[1:4]
    author = os.environ.get("AUTHOR", "")
    if author and author.lower() not in listed_submitters():
        activity, problems = "", [f"{quote(author)} is not on BRAVE's list of activity makers (`submitters.txt`). Ask BRAVE to add you."]
    else:
        activity, problems = check_submission(base, head, out)
    report = "\n".join(f"- {problem}" for problem in problems[:40])
    if len(problems) > 40:
        report += f"\n- … and {len(problems) - 40} more."
    print(report or f"{activity}: all checks passed.")
    if os.environ.get("GITHUB_OUTPUT"):
        end = "END_" + os.urandom(16).hex()
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write(f"activity={activity}\nreport<<{end}\n{report}\n{end}\n")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
