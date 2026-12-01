---
name: decisions-entry
description: Append the next numbered "## Step N: Title" entry (What / Why / Alternative / Learned) to docs/decisions.md. Use when the user asks to log, record or document a decision or a finished piece of work in decisions.md.
---

# decisions-entry

Append one entry to `docs/decisions.md`. Facts only: nothing that is not in the diff, the files,
a results file or what the user said in this conversation.

## 1. Find the number

```bash
grep -n "^## Step" docs/decisions.md | tail -3
```

N = the highest step number + 1. Do not renumber or edit older steps.

## 2. Collect the facts

Read what the entry will state before writing it: `git status` and `git diff` (or the files the
user named), the results file for an eval, the doc that was written. Every path, flag, number,
step reference and name in the entry must exist in the repo or come from the user. If a fact is
unknown or was not measured, say so in **Learned**; do not guess or round.

## 3. Write the entry

Append at the end of the file, after one blank line, in this shape (the format of Steps 44-48):

```markdown
## Step N: Short title (plan id if there is one, e.g. P9.4)

**What:** What was done and what exists now: files, commands, settings, numbers. Past tense.
No code was changed / which tests were added, if relevant.

**Why:** The problem or risk this solves, in the repo's own terms.

**Alternative:** What was considered and not chosen, each with the reason in brackets.

**Learned:** What the work showed (what behaved differently than assumed). Then "Limits:" with
what was not measured, not verified or not covered.
```

Rules:

- Four labelled paragraphs, separated by blank lines, in this order. One paragraph each.
- English. Code names, paths, flags and settings in backticks. Refer to other entries as
  "Step N". Link to docs by path (`docs/design/security.md`).
- Alternatives must be real ones that were discussed or are obvious; do not pad to a number.
- No secrets, API keys, access codes or personal data. Variables by name only.
- Do not claim a check passed that was not run. The developer runs ruff and pytest (CLAUDE.md),
  so do not write that they passed unless the user said so.

## 4. Finish

Show the user the entry as it was appended (the number and title are enough if it is long).
Do not commit.
