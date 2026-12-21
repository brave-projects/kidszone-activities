# Setup and approval, for BRAVE

## Set up once

1. **Organization.** On GitHub, create a free organization for BRAVE. Use an account made with a BRAVE email address, turn on two-factor login, and add a second BRAVE owner.
2. **Repository.** In it, create an empty **public** repository named `kidszone-activities`. (Free accounts can only publish public repositories.) Don't let GitHub add any files.
3. **Publishing.** Settings → Pages → Source: **GitHub Actions**.
4. **Activity makers.** Add their GitHub usernames to `submitters.txt`. They don't need to be members of the organization.
5. **Send the files.** In this folder, with ORGANIZATION replaced:

   ```bash
   git init -b main
   git config user.name "BRAVE KidsZone"
   git config user.email "NOREPLY-ADDRESS"
   git add .
   git commit -m "KidsZone activities"
   git remote add origin https://github.com/ORGANIZATION/kidszone-activities.git
   git push -u origin main
   ```

   Everyone can see the email address on a commit. For NOREPLY-ADDRESS, use the one GitHub shows under your account's Settings → Emails, ending in `@users.noreply.github.com`.

6. **Check it.** The **Actions** tab shows a green tick after a minute or two. The address is `https://ORGANIZATION.github.io/kidszone-activities/`.
7. **Protect the main branch.** Settings → Rules → Rulesets → New branch ruleset, for the default branch: require a pull request, require the status check `check`, block force pushes. Allow organization owners to bypass it, for step 4 and for changes to `tools/`.
8. **Connect KidsZone.** In WordPress, Settings → BRAVE KidsZone → **Activities address**: paste the address from step 6 and save. The card appears on the Middle School page.

Agree in writing with each activity maker that BRAVE may publish, change and keep using their activities.

## Approve an activity

1. Open the pull request. The comment must say **All checks passed**.
2. Open the review link and try the activity on a computer and a phone. Reviewers don't need a GitHub account.
3. If it's right, press **Merge pull request**. It is on KidsZone within about 15 minutes.
4. If not, write a comment saying what to change.

**Before merging, check that the version in the comment is the one that was reviewed.** A changed version gets a new link and needs a new look.

The checks catch mistakes. They can't judge whether an activity is correct, suitable for the age, or free of anything harmful, so someone must always try it. Have a developer look at the first few.

## Take an activity down

- **Quickly:** WordPress → Settings → BRAVE KidsZone, tick the activity under **Hide activities**. The card disappears; the direct link still works.
- **Completely:** an organization owner deletes its folder here.

## Stop someone submitting

Delete their name from `submitters.txt` and close their open pull requests.
