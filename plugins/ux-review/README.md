# ux-review (Claude Code plugin)

Reviews the UX of one website or app: walks the key user tasks step by step (cognitive walkthrough: does the person know what to do, see that it worked, recover from a wrong turn), checks Nielsen's 10 heuristics and 10 UX lenses (navigation, microcopy, forms, error states, trust, decision support, accessibility basics, mobile), and writes three files next to `audit.json`: `report.html` (a visual report with friction per task step), `handoff.md` (a hands-off brief for AI agents) and `tasks.json` (the same tasks for trackers), plus a 5-task usability-test plan. Before a redesign launch it reviews the candidate host and says ready or not ready, with the blockers listed separately.

## Install

```
/plugin marketplace add artemhorbenko/ux-review
/plugin install ux-review@ux-review
```

Then ask: "Do a UX review of example.com for a first-time buyer and give me the report and the hands-off brief."

## What it includes

- `skills/ux-review/` - the skill, its references, the report template, an example and scripts (`validate_audit.py`, `build_report.py`, `build_handoff.py`, `check_report.py`, `walk.py`, `site_facts.py`, `claims.py`, `diff_audit.py`).
- `hooks/` - a PostToolUse hook that runs `validate_audit.py` whenever Claude writes or edits an `audit.json`. It never blocks and exits quietly when Python is missing.
- `evals/` - `claude plugin eval` cases.

## Privacy

Every data source is used read-only. The walk never submits forms, payments, messages or sign-ups: `walk.py` aborts every non-GET request, cancels every form submit, holds navigations after the first load, closes popups, keeps WebSockets from connecting, and blocks analytics, form backends and schedulers as an extra layer. It rejects non-essential cookies, never logs in to someone's account and never solves CAPTCHAs. The scripts use only the Python standard library (`walk.py` and the render check use Playwright with its bundled Chromium), need no credentials and send nothing anywhere. Real reviews stay on your machine or in private artifacts.

MIT license.
