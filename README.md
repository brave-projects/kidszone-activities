# KidsZone activities

STEM activities for [KidsZone](https://braveprojects.org/kids-zone/) at The B.R.A.V.E. Project. Each folder in `activities/` is one activity. Approved activities appear on KidsZone by themselves.

**This repository is public. Never add student names, student codes or results.**

BRAVE staff: see [SETUP.md](SETUP.md).

## Make an activity

1. Press **Fork** at the top of this page to get your own copy.
2. In your copy, duplicate the folder `activities/secret-message` and rename it, for example `activities/pizza-party`. Use lowercase letters, digits and hyphens. The name can't change later.
3. Edit the files:

   | File | What it holds |
   |---|---|
   | `activity.json` | What the KidsZone card shows |
   | `index.html` | The whole activity |
   | `thumbnail.webp` | The card's picture, 16:9 (`.svg`, `.png` and `.jpg` also work) |

4. In `index.html`, change `activity:'secret-message'` to your folder's name.
5. Open a **pull request** to this repository. Send one activity at a time.

Within a few minutes a comment appears on your pull request. It lists what to fix, or links to a review copy for BRAVE to try. Fix things in the same pull request; it is checked again each time.

### activity.json

```json
{
  "title": "Budget a Pizza Party",
  "summary": "Plan a party for your class without running out of money.",
  "age": "middle-school",
  "subjects": ["Math", "Financial literacy"],
  "minutes": 20,
  "image": "thumbnail.webp"
}
```

- `title`: up to 80 characters. `summary`: up to 180.
- `age`: `preschool`, `elementary`, `middle-school` or `high-school`.
- `subjects`: 1 to 3. `minutes`: a whole number.
- `image`: optional.

### Rules

- **No personal information.** Never ask for a name, email, phone number, birthday, photo or real password. The only thing a student types about themselves is their student code.
- **Nothing from other sites:** no outside scripts, fonts, pictures, videos, trackers or links. Put files in your folder. Montserrat and Lato are in `fonts/`.
- **Save with `braveFinish()` only**, and show the student the message it returns. The steps are at the top of `brave-finish.js`.
- **Save the student's first quiz answer**, even if they correct it.
- **Works for everyone:** phones, older Chromebooks, slow internet (under 3 MB in all), keyboards and screen readers.
- Include a link back to KidsZone.

The published page can't contact any site except braveprojects.org, even if the checks miss something.

### Try it on your computer

You need [Python](https://www.python.org/downloads/) 3.9 or later, and nothing else.

```bash
python3 tools/check.py pizza-party
python3 tools/build.py
python3 -m http.server 8000 --directory _site
```

Then open `http://localhost:8000/activities/pizza-party/`. Saving a finish does not work there; it does once the activity is on KidsZone.

## How it works

| File | Job |
|---|---|
| `tools/check.py` | The rules above |
| `tools/submission.py` | Reads one pull request without running anything in it |
| `tools/build.py` | Builds the site and `activities.json`, the list KidsZone reads |
| `.github/workflows/activities.yml` | Runs them, publishes, and comments on the pull request |
| `tests/` | `python3 -m unittest discover -s tests` |
