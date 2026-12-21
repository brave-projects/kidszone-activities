#!/usr/bin/env python3
"""Check KidsZone activities against BRAVE's rules.

    python3 tools/check.py                    every activity
    python3 tools/check.py secret-message     one activity

Uses only Python itself, nothing to install. These checks catch mistakes; they
cannot prove a page is harmless, so a person still looks at every activity.
As a second lock, tools/build.py adds a rule to every published page that makes
the browser refuse anything from other sites.
"""
import json
import posixpath
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ID = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
FILE = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]*(/[A-Za-z0-9_-][A-Za-z0-9._-]*)*")
TYPES = {".html", ".json", ".css", ".js", ".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".woff2", ".mp3", ".mp4", ".vtt"}
IMAGES = {".svg", ".png", ".jpg", ".jpeg", ".webp"}
MAX_BYTES = 3_000_000
SHARED = "brave-finish.js"

# The same limits as the website (kids-activities.js in the brave-redesign plugin).
AGES = ("preschool", "elementary", "middle-school", "high-school")

# Hosts a page may mention. The example.* names are reserved and lead nowhere.
HOSTS = {"braveprojects.org", "www.braveprojects.org", "www.w3.org", "example.com", "www.example.com", "example.org", "example.net"}
URL = re.compile(r"(?:\b(?:https?|wss?|ftp):|(?<=[\"'`(=]))\s*//+([^/\s\"'`<>)?#\\]+)", re.I)

BANNED = (
    (r"\bfetch\s*\(|XMLHttpRequest|sendBeacon|\bWebSocket\b|EventSource|RTCPeerConnection|importScripts", "sends or loads data itself. Only braveFinish() may do that"),
    (r"\beval\s*\(|\bnew\s+Function\b", "runs text as code"),
    (r"document\s*\.\s*cookie|cookieStore", "uses cookies"),
    (r"\bgeolocation\b", "asks for the student's location"),
    (r"getUserMedia|mediaDevices", "uses the camera or microphone"),
    (r"serviceWorker", "installs a service worker"),
    (r"\bzaraz\b|googletagmanager|google-analytics|\bgtag\s*\(|\bfbq\s*\(", "contains tracking code"),
    (r"window\.claude", "contains leftover code from the tool it was made with"),
)
INPUT_TYPES = {
    "email": "an email address", "tel": "a phone number", "password": "a password (use a normal text box, and ask for a made-up one)",
    "file": "a file", "date": "a date", "month": "a date", "datetime-local": "a date",
}
PERSONAL = re.compile(
    r"\b(your|first|last|full|student|child'?s?)\s+(own\s+)?(first\s+|last\s+|full\s+)?names?\b|^\s*names?\b\s*[:*]?\s*$|\be[- ]?mail\b|\bphone\b|\bbirth(day|date)\b|\bdate of birth\b|\bhome address\b|\byour (address|school|age)\b",
    re.I,
)
ASKS_NAME = re.compile(r"\b(type|enter|write|code|spell|put)\s+(in\s+)?your\s+(own\s+)?(first\s+|last\s+|full\s+)?name\b", re.I)


def quote(text):
    """Text from a submission, made safe to show in a GitHub comment."""
    return "`" + re.sub(r"[^\x20-\x7e]|`", "?", str(text))[:80] + "`"


class Page(HTMLParser):
    """Collects what the checks need from index.html."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []        # (name, attributes)
        self.scripts = []     # text of inline scripts
        self.styles = []      # text of inline styles
        self.text = []        # visible text, one entry per piece
        self.fields = []      # (attributes, text of the label around it)
        self.labels = {}      # field id -> label text
        self.title = ""
        self._open = []       # open script, style, title and label elements
        self._label = None

    def handle_starttag(self, tag, attrs):
        attrs = {name: value or "" for name, value in attrs}
        self.tags.append((tag, attrs))
        if tag in ("script", "style", "title"):
            self._open.append(tag)
            getattr(self, tag + "s", []).append("")
        elif tag == "label":
            self._label = {"for": attrs.get("for", ""), "text": "", "fields": []}
        elif tag in ("input", "select", "textarea"):
            field = {"attrs": attrs, "label": None, "tag": tag}
            self.fields.append(field)
            if self._label is not None:
                self._label["fields"].append(field)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if self._open and self._open[-1] == tag:
            self._open.pop()
        elif tag == "label" and self._label is not None:
            text = " ".join(self._label["text"].split())
            for field in self._label["fields"]:
                field["label"] = text
            if self._label["for"]:
                self.labels[self._label["for"]] = text
            self._label = None

    def handle_data(self, data):
        inside = self._open[-1] if self._open else ""
        if inside == "script":
            self.scripts[-1] += data
        elif inside == "style":
            self.styles[-1] += data
        elif inside == "title":
            self.title += data
        else:
            self.text.append(data)
            if self._label is not None:
                self._label["text"] += data


def other_sites(text):
    """Hosts named in code or an address that are not allowed."""
    hosts = {match.group(1).lower().split("@")[-1].split(":")[0].rstrip(".") for match in URL.finditer(text)}
    return sorted(host for host in hosts if host not in HOSTS)


class Checker:
    def __init__(self, folder, shared=ROOT):
        self.folder = Path(folder)
        self.shared = Path(shared)
        self.id = self.folder.name
        self.problems = []
        self.files = {}

    def problem(self, where, message):
        line = f"{quote(where)}: {message}"
        if line not in self.problems:
            self.problems.append(line)

    def run(self):
        if not ID.fullmatch(self.id):
            self.problem(self.id, "the folder name may only have lowercase letters, digits and single hyphens, such as `secret-message`.")
        self.read_files()
        if "index.html" not in self.files:
            self.problem("index.html", "is missing.")
        if "activity.json" not in self.files:
            self.problem("activity.json", "is missing. Copy the one from `activities/secret-message`.")
        else:
            self.check_details()
        for name, path in self.files.items():
            kind = path.suffix.lower()
            if kind in (".html", ".js", ".css", ".svg", ".json", ".vtt"):
                text = self.read(name)
                if text is None:
                    continue
                if name == "index.html":
                    self.check_page(text)
                elif kind == ".js":
                    self.check_code(name, text)
                elif kind == ".css":
                    self.check_style(name, text)
                elif kind == ".svg":
                    self.check_svg(name, text)
        return self.problems

    def read_files(self):
        total = 0
        for path in sorted(self.folder.rglob("*")):
            name = path.relative_to(self.folder).as_posix()
            if name.split("/")[-1] in (".DS_Store", "Thumbs.db"):
                continue  # Made by the computer; never published.
            if path.is_symlink():
                self.problem(name, "is a link to another file. Add the file itself.")
            elif path.is_dir():
                continue
            elif not FILE.fullmatch(name):
                self.problem(name, "file names may only have letters, digits, hyphens, underscores and dots.")
            elif path.suffix.lower() not in TYPES:
                self.problem(name, "this type of file is not allowed.")
            elif path.suffix.lower() == ".html" and name != "index.html":
                self.problem(name, "put the whole activity in `index.html`.")
            else:
                total += path.stat().st_size
                self.files[name] = path
        if total > MAX_BYTES:
            self.problem(self.id, f"the files add up to {total / 1e6:.1f} MB. Keep an activity under {MAX_BYTES / 1e6:.0f} MB, for slow school internet.")

    def read(self, name):
        if self.files[name].stat().st_size > MAX_BYTES:
            return None  # Already reported by size.
        try:
            return self.files[name].read_bytes().decode("utf-8-sig")
        except UnicodeDecodeError:
            self.problem(name, "is not saved as UTF-8 text.")
            return None

    # ---------- activity.json ----------

    def check_details(self):
        name = "activity.json"
        text = self.read(name)
        try:
            data = json.loads(text or "")
        except (ValueError, RecursionError):
            return self.problem(name, "is not valid JSON. Look for a missing quote or comma.")
        if not isinstance(data, dict):
            return self.problem(name, "must be one { } object.")
        for key in data:
            if key not in ("title", "summary", "age", "subjects", "minutes", "image"):
                self.problem(name, f"{quote(key)} is not used. Check its spelling or remove it.")
        for key, longest in (("title", 80), ("summary", 180)):
            value = data.get(key)
            if not isinstance(value, str) or not value.strip() or len(value) > longest:
                self.problem(name, f"`{key}` must be text of up to {longest} characters.")
        if data.get("age") not in AGES:
            self.problem(name, "`age` must be one of " + ", ".join(f"`{age}`" for age in AGES) + ".")
        subjects = data.get("subjects")
        if not isinstance(subjects, list) or not 1 <= len(subjects) <= 3 or not all(isinstance(one, str) and one.strip() and len(one) <= 30 for one in subjects):
            self.problem(name, "`subjects` must be a list of 1 to 3 subjects, each up to 30 characters.")
        minutes = data.get("minutes")
        if type(minutes) is not int or not 1 <= minutes <= 240:
            self.problem(name, "`minutes` must be a whole number, such as 15.")
        image = data.get("image")
        if image is not None and (not isinstance(image, str) or image not in self.files or Path(image).suffix.lower() not in IMAGES):
            self.problem(name, "`image` must be the name of a picture in this folder, such as `thumbnail.webp`.")

    # ---------- index.html ----------

    def check_page(self, text):
        name = "index.html"
        page = Page()
        page.feed(text)
        page.close()
        tags = page.tags
        first = lambda tag: next((attrs for found, attrs in tags if found == tag), None)

        if not (first("html") or {}).get("lang"):
            self.problem(name, 'add the language: `<html lang="en">`.')
        if not page.title.strip():
            self.problem(name, "add a `<title>`.")
        viewport = next((attrs.get("content", "") for tag, attrs in tags if tag == "meta" and attrs.get("name", "").lower() == "viewport"), None)
        if viewport is None:
            self.problem(name, 'add `<meta name="viewport" content="width=device-width, initial-scale=1">`, so it fits phones.')
        elif re.search(r"user-scalable\s*=\s*(no|0)|maximum-scale\s*=\s*1(\.0*)?\b", viewport):
            self.problem(name, "the viewport setting stops students zooming in. Remove `user-scalable` and `maximum-scale`.")
        if sum(tag == "h1" for tag, _ in tags) != 1:
            self.problem(name, "needs exactly one main heading, `<h1>`.")

        for tag, attrs in tags:
            self.check_tag(name, tag, attrs)
        for script in page.scripts:
            self.check_code(name, script)
        for style in page.styles:
            self.check_style(name, style)
        self.check_fields(name, page)
        self.check_finish(name, tags, page.scripts)

        for sentence in re.split(r"(?<=[.!?])\s|\n", "".join(page.text)):
            if ASKS_NAME.search(sentence) and not re.search(r"\b(never|not|don['’]t)\b", sentence, re.I):
                self.problem(name, f"{quote(sentence.strip())} asks for a name. Ask for a word or a made-up name instead.")

    def check_tag(self, name, tag, attrs):
        if tag in ("object", "embed", "applet", "base", "frame", "frameset", "portal"):
            self.problem(name, f"`<{tag}>` is not allowed.")
        if tag == "iframe":
            if attrs.get("src"):
                self.problem(name, "an `<iframe>` may not load a page. To show HTML a student wrote, use `srcdoc`.")
            if "sandbox" not in attrs:
                self.problem(name, "an `<iframe>` needs the `sandbox` attribute.")
        if tag == "meta" and attrs.get("http-equiv", "").lower() in ("refresh", "content-security-policy"):
            self.problem(name, f"`<meta http-equiv=\"{attrs['http-equiv'].lower()}\">` is not allowed.")
        if tag == "img" and "alt" not in attrs:
            self.problem(name, f"the picture {quote(attrs.get('src', ''))} needs `alt` text. Use `alt=\"\"` if it is only decoration.")
        if tag == "form" and attrs.get("action"):
            self.problem(name, "a `<form>` may not send anywhere. Remove `action`.")
        if tag == "script" and "data-site" in attrs:
            self.problem(name, "remove `data-site` from the script.")
        for key, value in attrs.items():
            if key in ("src", "href", "xlink:href", "poster", "data", "action", "formaction", "background"):
                self.check_address(name, value, link=tag in ("a", "area"))
            elif key in ("srcset", "imagesrcset"):
                for one in value.split(","):
                    self.check_address(name, (one.split() or [""])[0])
            elif key == "style":
                self.check_style(name, value)
            elif key.startswith("on"):
                self.check_code(name, value)
            elif key == "srcdoc":
                self.check_code(name, value)

    def check_address(self, name, address, link=False):
        """A file the page loads, or a page it links to."""
        address = re.sub(r"[\t\r\n]", "", address).strip().replace("\\", "/")
        if not address or address.startswith("#"):
            return
        if address.startswith("//") or re.match(r"[a-z][a-z0-9+.-]*:", address, re.I):
            if not link and re.match(r"data:(image|audio|font)/", address, re.I):
                return
            if link and re.match(r"https://(www\.)?braveprojects\.org(/|$)", address, re.I):
                return
            if link:
                self.problem(name, f"links to {quote(address)}. Activities may only link to braveprojects.org.")
            else:
                self.problem(name, f"loads {quote(address)} from another site. Put the file in this folder instead.")
            return
        target = posixpath.normpath(posixpath.join("activities", self.id, re.split(r"[?#]", address)[0]))
        inside = f"activities/{self.id}/"
        if address.startswith("/") or not (target + "/").startswith(inside):
            if target == SHARED or (target.startswith("fonts/") and (self.shared / target).is_file()):
                return
            self.problem(name, f"{quote(address)} is outside this folder. Only `../../{SHARED}` and `../../fonts/` are shared.")
        elif target + "/" != inside and target[len(inside):] not in self.files:
            self.problem(name, f"{quote(address)} does not exist in this folder. Capital letters count.")

    def check_code(self, name, text):
        for host in other_sites(text):
            self.problem(name, f"the code mentions another site, {quote(host)}.")
        for pattern, message in BANNED:
            found = re.search(pattern, text)
            if found:
                self.problem(name, f"{quote(found.group(0))} {message}.")

    def check_style(self, name, text):
        for address in re.findall(r"url\(\s*[\"']?([^\"')]+)|@import\s+[\"']([^\"']+)", text, re.I):
            address = address[0] or address[1]
            # Addresses in a .css file start from that file.
            self.check_address(name, address if ":" in address or address.startswith("/") else posixpath.join(posixpath.dirname(name), address))
        if "light-dark(" in text:
            self.problem(name, "`light-dark()` does not work on older Chromebooks. Use normal colors, and `@media (prefers-color-scheme: dark)` for dark ones.")

    def check_svg(self, name, text):
        if re.search(r"<\s*script|<\s*foreignObject|\son\w+\s*=|<!ENTITY|javascript:", text, re.I):
            self.problem(name, "contains code. Export the picture again without scripts.")
        if re.search(r"(href|src)\s*=\s*[\"']\s*(?!#|data:image/)", text, re.I) or other_sites(re.sub(r"\sxmlns(:\w+)?\s*=\s*([\"']).*?\2", "", text)):
            self.problem(name, "loads something from outside the picture. Export it with everything embedded.")

    def check_fields(self, name, page):
        for field in page.fields:
            attrs = field["attrs"]
            kind = attrs.get("type", "text").lower() if field["tag"] == "input" else field["tag"]
            if kind in ("hidden", "button", "submit", "reset", "image"):
                continue
            label = field["label"] or page.labels.get(attrs.get("id", "")) or attrs.get("aria-label", "")
            shown = quote(label or attrs.get("id") or attrs.get("name") or kind)
            if kind in INPUT_TYPES:
                self.problem(name, f"the field {shown} asks for {INPUT_TYPES[kind]}.")
            if kind in ("radio", "checkbox", "range", "color"):
                words = []  # Nothing is typed here, so any topic is fine.
            else:
                words = [label, attrs.get("placeholder", ""), attrs.get("name", ""), attrs.get("id", "")]
            if attrs.get("autocomplete", "off").lower() not in ("off", "") or any(PERSONAL.search(re.sub(r"[-_]", " ", one)) for one in words):
                self.problem(name, f"the field {shown} looks like it asks for personal information. Ask only for the student code.")
            if not label.strip() and "aria-labelledby" not in attrs:
                self.problem(name, f"the field {shown} needs a `<label>` or `aria-label`, for students using a screen reader.")

    def check_finish(self, name, tags, scripts):
        if not any(tag == "script" and attrs.get("src", "").endswith("../../" + SHARED) for tag, attrs in tags):
            self.problem(name, f'load the finish script: `<script src="../../{SHARED}"></script>`.')
        code = "\n".join(scripts + [self.read(one) or "" for one in self.files if one.endswith(".js")])
        if "braveFinish(" not in code:
            self.problem(name, "never calls `braveFinish()`, so a finish would not be saved.")
        elif not re.search(r"""activity["']?\s*:\s*(["'`])""" + re.escape(self.id) + r"\1", code):
            self.problem(name, f"`braveFinish()` must send `activity: '{self.id}'`, the name of this folder." if ID.fullmatch(self.id) else "`braveFinish()` must send the name of this folder.")
        if not any(tag == "a" and re.match(r"https://(www\.)?braveprojects\.org/kids-zone/", attrs.get("href", "")) for tag, attrs in tags):
            self.problem(name, 'add a way back: `<a href="https://braveprojects.org/kids-zone/">Back to KidsZone</a>`.')


def check_activity(folder, shared=ROOT):
    """Problems with one activity folder, as sentences. Empty when it is fine."""
    return Checker(folder, shared).run()


def activity_folders(root=ROOT):
    return sorted(path for path in (Path(root) / "activities").iterdir() if path.is_dir())


def main():
    wanted = [name.strip("/").split("/")[-1] for name in sys.argv[1:]]
    folders = [ROOT / "activities" / name for name in wanted] if wanted else activity_folders()
    failed = False
    for folder in folders:
        problems = check_activity(folder) if folder.is_dir() else ["there is no such folder."]
        print(f"{'OK  ' if not problems else 'FIX '} {folder.name}")
        for problem in problems:
            print(f"      - {problem}")
        failed = failed or bool(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
