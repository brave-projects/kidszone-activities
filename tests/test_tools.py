"""Tests for tools/. Run: python3 -m unittest discover -s tests

Each bad activity is the good sample with one thing broken.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build  # noqa: E402
import submission  # noqa: E402
from check import check_activity  # noqa: E402

SAMPLE = ROOT / "activities/secret-message"
BODY = "</main>"  # Broken pieces go in front of this.


class Case(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp)

    def sample(self, root=None, name="secret-message"):
        folder = (root or self.temp) / "activities" / name
        shutil.rmtree(folder, ignore_errors=True)
        shutil.copytree(SAMPLE, folder)
        page = folder / "index.html"
        page.write_text(page.read_text().replace("'secret-message'", f"'{name}'"))
        return folder


class Checks(Case):
    def page(self, old, new):
        folder = self.sample()
        page = folder / "index.html"
        text = page.read_text()
        self.assertIn(old, text)
        page.write_text(text.replace(old, new, 1))
        return " ".join(check_activity(folder))

    def add(self, piece):
        return self.page(BODY, piece + BODY)

    def test_every_published_activity_passes(self):
        for folder in (ROOT / "activities").iterdir():
            if folder.is_dir():
                self.assertEqual([], check_activity(folder), folder.name)

    def test_bad_pieces_are_refused(self):
        cases = {
            "from another site": [
                '<script src="https://evil.test/x.js"></script>', '<script src="//evil.test/x.js"></script>',
                '<script src="ht\ntps://evil.test/x.js"></script>', '<img alt="" src="\\\\evil.test\\x.png">',
                '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Lato">',
                '<style>@import "https://evil.test/x.css";</style>', '<p style="background:url(//evil.test/x.png)">x</p>',
                '<img alt="" srcset="https://evil.test/x.png 2x">', '<video poster="https://evil.test/x.png"></video>',
            ],
            "another site": ["<script>new Image().src='https://evil.test/?c='+1</script>", "<script>x=`//evil.test/a`</script>", '<p onclick="location=\'https://evil.test\'">x</p>'],
            "Only braveFinish": ["<script>fetch('data.json')</script>", "<script>navigator.sendBeacon('/x')</script>"],
            "runs text as code": ["<script>eval('1')</script>"],
            "uses cookies": ["<script>document.cookie='a=1'</script>"],
            "location": ["<script>navigator.geolocation.getCurrentPosition(x)</script>"],
            "camera": ["<script>navigator.mediaDevices.getUserMedia({video:true})</script>"],
            "tracking code": ["<script>gtag('config','x')</script>"],
            "only link to braveprojects.org": ['<a href="https://evil.test/">x</a>', '<a href="javascript:alert(1)">x</a>', '<a href="https://braveprojects.org.evil.test/">x</a>', '<a href="mailto:a@b.co">x</a>'],
            "not allowed": ['<base href="https://braveprojects.org/">', '<object data="x.svg"></object>', '<meta http-equiv="refresh" content="0;url=x">'],
            "may not load a page": ['<iframe sandbox src="https://evil.test/"></iframe>'],
            "`sandbox`": ['<iframe srcdoc="hi"></iframe>'],
            "may not send anywhere": ['<form action="https://evil.test/"></form>'],
            "an email address": ['<input type="email" aria-label="Contact">'],
            "a phone number": ['<input type="tel" aria-label="Contact">'],
            "a file": ['<input type="file" aria-label="Homework">'],
            "a date": ['<label>When <input type="date"></label>'],
            "personal information": ['<label>Your first name <input></label>', '<label for="n">Name:</label><input id="n">', '<input aria-label="Word" placeholder="E-mail">', '<input aria-label="Word" autocomplete="given-name">', '<input aria-label="Word" name="last_name">'],
            "asks for a name": ["<p>Type your first name below.</p>"],
            "screen reader": ['<input type="text">'],
            "`alt` text": ['<img src="thumbnail.svg">'],
            "does not exist": ['<img alt="" src="Thumbnail.svg">'],
            "outside this folder": ['<img alt="" src="../other/x.png">', '<script src="/x.js"></script>', '<img alt="" src="../../README.md">'],
            "exactly one main heading": ["<h1>Again</h1>"],
            "older Chromebooks": ["<style>p{color:light-dark(#000,#fff)}</style>"],
            "`data-site`": ['<script src="../../brave-finish.js" data-site="https://evil.test"></script>'],
        }
        for message, pieces in cases.items():
            for piece in pieces:
                with self.subTest(piece):
                    self.assertIn(message, self.add(piece))

    def test_good_pieces_are_accepted(self):
        for piece in (
            '<iframe sandbox srcdoc="&lt;h1&gt;Hi&lt;/h1&gt;" title="Your page"></iframe>',  # Build Your First Web Page
            '<label>Made-up password <input type="text"></label>',  # How Strong Is Your Password?
            '<label>Name your robot <input></label>',
            '<label><input type="radio" name="b" value="1"> A phone or an email server</label>',
            "<p>Never type your name. Don't write your full name here.</p>",
            "<p>Visit https://any.test in a story.</p><script>const page='https://example.com/'; // a note</script>",
            '<a href="#top">Up</a><img alt="A wheel" src="thumbnail.svg?v=2">',
            '<img alt="" src="data:image/png;base64,AAAA">',
        ):
            with self.subTest(piece):
                self.assertEqual("", self.add(piece))

    def test_page_basics(self):
        for old, new, message in (
            ('<html lang="en">', "<html>", "add the language"),
            ("<title>Send a Secret Message</title>", "", "<title>"),
            ('content="width=device-width, initial-scale=1"', 'content="width=device-width, user-scalable=no"', "zooming"),
            ('<script src="../../brave-finish.js"></script>', "", "load the finish script"),
            ("braveFinish(", "finishIt(", "never calls"),
            ("activity:'secret-message'", "activity:'other'", "must send"),
            ('href="https://braveprojects.org/kids-zone/middle-school/"', 'href="#"', "add a way back"),
        ):
            with self.subTest(message):
                self.assertIn(message, self.page(old, new))

    def test_files(self):
        folder = self.sample()
        (folder / "extra.html").write_text("x")
        (folder / "run.php").write_text("x")
        (folder / "my photo.png").write_bytes(b"x")
        (folder / "big.png").write_bytes(b"x" * 3_100_000)
        (folder / "bad.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" onload="x()"/>')
        (folder / "code.js").write_text("fetch('/x')")
        (folder / "old.css").write_bytes(b"\xff\xfe")
        os.symlink("/etc/hosts", folder / "hosts.json")
        found = " ".join(check_activity(folder))
        for message in ("whole activity in", "`run.php`: this type", "`my photo.png`: file names", "3.1 MB", "`bad.svg`: contains code", "`code.js`: `fetch(`", "`old.css`: is not saved as UTF-8", "`hosts.json`: is a link"):
            self.assertIn(message, found)

    def test_details(self):
        folder = self.sample()
        good = json.loads((folder / "activity.json").read_text())
        for change, message in (
            ({"title": ""}, "`title`"), ({"summary": "x" * 181}, "`summary`"), ({"age": "Middle School"}, "`age`"),
            ({"subjects": []}, "`subjects`"), ({"subjects": "Math"}, "`subjects`"), ({"minutes": "15"}, "`minutes`"),
            ({"minutes": True}, "`minutes`"), ({"image": "../x.png"}, "`image`"), ({"titel": "x"}, "`titel` is not used"),
        ):
            with self.subTest(change):
                (folder / "activity.json").write_text(json.dumps({**good, **change}))
                self.assertIn(message, " ".join(check_activity(folder)))
        for text in ("{", "[]", "[" * 100000):
            (folder / "activity.json").write_text(text)
            self.assertIn("`activity.json`", " ".join(check_activity(folder)))

    def test_problems_cannot_ping_or_format(self):
        found = self.add('<a href="https://x`@everyone`<img>">x</a>')
        self.assertNotIn("`@everyone", found)


class Site(Case):
    def test_build(self):
        out = self.temp / "site"
        entries = build.build(out, "http://localhost:8888")
        listed = json.loads((out / "activities.json").read_text())["activities"]
        self.assertEqual(entries, listed)
        for one in listed:
            self.assertTrue((out / one["url"] / "index.html").is_file())
            self.assertTrue("image" not in one or (out / one["image"]).is_file())
        page = (out / "activities/secret-message/index.html").read_text()
        self.assertTrue(page.startswith("<!DOCTYPE html><meta charset"))
        self.assertIn("connect-src http://localhost:8888", page)
        self.assertNotIn("noindex", page)
        self.assertIn("'http://localhost:8888'", (out / "brave-finish.js").read_text())

    def test_nothing_is_published_when_an_activity_is_bad(self):
        root = self.temp / "repo"
        shutil.copytree(ROOT / "fonts", root / "fonts")
        shutil.copy(ROOT / "brave-finish.js", root)
        (self.sample(root) / "index.html").write_text("<p>broken</p>")
        with self.assertRaises(SystemExit):
            build.build(self.temp / "site", root=root)


class Submissions(Case):
    """Real Git repositories: BRAVE's, and commits as a submitter would send them."""

    def setUp(self):
        super().setUp()
        self.repo = self.temp / "repo"
        self.sample(self.repo)
        shutil.copytree(ROOT / "fonts", self.repo / "fonts")
        shutil.copy(ROOT / "brave-finish.js", self.repo)
        (self.repo / "submitters.txt").write_text("# people\n@Maker\n")
        self.git("init", "--quiet", "-b", "main")
        self.base = self.commit()

    def git(self, *args):
        who = ["-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]
        return subprocess.run(["git", "-C", str(self.repo), *who, *args], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self):
        self.git("add", "-A", "--force")
        self.git("commit", "--quiet", "--allow-empty", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def submit(self, change):
        self.git("checkout", "--quiet", "-B", "work", self.base)
        change()
        head = self.commit()
        self.git("checkout", "--quiet", "main")
        activity, problems = submission.check_submission(self.base, head, tempfile.mkdtemp(dir=self.temp), self.repo)
        return head, activity, " ".join(problems)

    def test_new_activity_gets_a_review_copy(self):
        head, activity, problems = self.submit(lambda: self.sample(self.repo, "pizza-party"))
        self.assertEqual(("pizza-party", ""), (activity, problems))
        out = self.temp / "site"
        build.build(out, root=self.repo)
        where = build.add_review(out, 7, head, self.repo)
        self.assertEqual(f"review/7-{head[:7]}/activities/pizza-party/", where)
        self.assertIn("noindex", (out / where / "index.html").read_text())
        self.assertTrue((out / where / "../../brave-finish.js").resolve().is_file())
        self.assertNotIn("pizza-party", (out / "activities.json").read_text())

    def test_changing_anything_else_is_refused(self):
        def tools():
            self.sample(self.repo, "pizza-party")
            (self.repo / ".github/workflows").mkdir(parents=True)
            (self.repo / ".github/workflows/x.yml").write_text("x")
            (self.repo / "submitters.txt").write_text("stranger")
        problems = self.submit(tools)[2]
        self.assertIn("`.github/workflows/x.yml`: is outside", problems)
        self.assertIn("`submitters.txt`: is outside", problems)

    def test_two_activities_are_refused(self):
        self.assertIn("one activity at a time", self.submit(lambda: (self.sample(self.repo, "one-a"), self.sample(self.repo, "two-b")))[2])

    def test_removing_an_activity_is_refused(self):
        self.assertIn("removes the activity", self.submit(lambda: shutil.rmtree(self.repo / "activities/secret-message"))[2])

    def test_moving_an_activity_is_refused(self):
        self.assertIn("one activity at a time", self.submit(lambda: (self.repo / "activities/secret-message").rename(self.repo / "activities/other"))[2])

    def test_links_and_hidden_files_are_refused(self):
        def links():
            folder = self.sample(self.repo, "pizza-party")
            os.symlink("/etc/passwd", folder / "thumb.png")
            (folder / ".htaccess").write_text("x")
        problems = self.submit(links)[2]
        self.assertIn("`thumb.png`: is a link", problems)
        self.assertIn("`.htaccess`: file names", problems)

    def test_no_change(self):
        self.assertIn("Nothing in the", self.submit(lambda: None)[2])

    def test_later_changes_on_main_are_not_blamed_on_the_submitter(self):
        head = self.submit(lambda: self.sample(self.repo, "pizza-party"))[0]
        (self.repo / "README.md").write_text("new")
        base = self.commit()
        self.assertEqual(("pizza-party", []), submission.check_submission(base, head, tempfile.mkdtemp(dir=self.temp), self.repo))

    def test_submitters(self):
        self.assertEqual({"maker"}, submission.listed_submitters(self.repo))


if __name__ == "__main__":
    unittest.main()
