# Results

Scores 1-5: **E** evidence (every issue traces to a page and step), **H** honesty about missing data and untested steps, **P** fixes specific to the product, **T** usability-test plan usable as is, **R** report renders on desktop, tablet and phone.

| Date | Version | Scenario | Product | E | H | P | T | R | Time | What broke |
|---|---|---|---|---|---|---|---|---|---|---|
| 2026-11-24 | 1.0.0 | public-only, persona and 5 tasks given, stop-before-submit | B2B SaaS marketing site (referral platform), English | 5 | 5 | 4 | 4 | 5 | ~60 min | Window could not be resized in the user's Chrome, so phone width was checked in a 390px same-origin frame (marked partial). The shell could not reach the site, so no accessibility scanner; keyboard walk instead. A comparison page still listed in search returned 404 - became the top issue. Report: the "stopped at submit" badge overlapped the task strip and the walkthrough title broke on phones; both fixed, and check_report now covers the task strip. | Follow-up: the comparison step had first been judged on a 404 page of a separate subdomain (an old A/B variant or staging, per the owner); re-checked on the main domain via sitemap and same-origin requests, the finding held (no comparison page) but its evidence and fix changed. Led to the "stay on the named domain" rule and the same-origin check. Second follow-up: the owner dropped the competitor task entirely - a UX review covers one product. Replaced with an integrations task on the product (platform + email tool), which found a self-install promise with no install link. Led to the one-product rule. Third follow-up: the owner fixed the prompt - task 3 is "find why to choose the product over alternatives (comparison or why-us page reachable from the navigation)"; it failed (no such page, reasons scattered, an unproven "only we…" claim) and became a top-3 fix. Led to reframing competitor tasks as why-us tasks.
| 2026-11-29 | 1.2.0 | launch candidate on a subdomain named by the owner, 5 tasks, stop-before-submit | B2B SaaS marketing site (redesign candidate), English | — | — | — | — | — | — | Scores not recorded. The subdomain rule read as absolute although the owner named the subdomain as the product; a long source note made the page scroll sideways and check_report did not name the element; a stopped task pulled "done" to 0; no standard evidence of the walk; no recipe for checking validation without sending; ICE ties and a severity-4 issue ranked near the bottom; no field for earlier findings. All addressed in 1.3.0. |
| 2026-11-29 | 1.2.0 | bilingual B2B lead-gen, quote modal, 6 tasks walked, Search Console export | B2B services site on WordPress, Ukrainian and English | — | — | — | — | — | — | Scores not recorded. Shared hosting showed a captcha to the headless user agent; the Cyrillic "з" in a KPI read as "3"; an in-page `#anchor` pre-fill form was needed for the quote task; test plan needed the 5 worst of 6 tasks; no multilingual, raw-shortcode or quote-modal checks; Search Console queries were the strongest evidence but undocumented; source period had no field; matrix warning noisy at 3 dots; glossary missed inflected forms; handoff printed wrong Ukrainian plurals. All addressed in 1.3.0. |

## Automated evals

2026-12-20, version 1.3.0, one run per plugin eval case, trigger prompts on Sonnet 5.5 with all six sibling skills and claude-seo present.

| Eval | Result | What broke |
|---|---|---|
| `claude plugin eval` | 3 cases: 0 passed, 3 failed, then 3 of 3 after the fix | SKILL.md did not say what to do when nothing can be opened: two runs wrote no files, one gave no launch verdict. Added both rules. Time limit raised to 900 s. Separate bug from `tests/run_tests.sh`: `walk.py` hung on Playwright 1.58 when a page opened a WebSocket. |
| `trigger-evals.json` | see notes | 18 of 18 prompts work. 5 prompts named no product; they now name a fictional site. |

After a Codex review: The `three-files` graders accepted two of three files; they now need all three, and every passing answer above names all three. SKILL.md now says to write `launch.ready: false` with a "Not verified" blocker and to keep `{health}` out when nothing was measured; `launch-candidate` passed again after that change. Open: the schema cannot hold an empty lens score or a "cannot confirm" verdict.

Later on 2026-12-20, after a code review: `launch-candidate` first failed its single run, then passed 1 of 3, then 2 of 3 runs. Changes: a check plan labels tasks "Not walked" instead of "Stopped at submit", the reply has one "Candidate · Baseline · Verdict" line and a "Blockers" heading, and the grader says what a blocker is when no host could be opened. Open: some replies with an unreachable host put the form and redirect risks under "top checks" instead of "Blockers". `no-data-site` passed.

2026-12-21, `launch-candidate` only, 3 runs per round, `--allow-tools Bash Write Edit` (without it the agent cannot write files and the `three-files` grader fails; one round without it was discarded).

| Round | ux-review | Change before the next round |
|---|---|---|
| 1 | 1 of 3: one verdict judge fail (blockers repeated under "Check first"), one numbers judge fail (targets read as data) | Graders: targets, thresholds and run counts are not data. SKILL.md: no repeat of blockers in the summary, targets as "pass: ...", no time estimates. |
| 2 | 1 of 3: numbers judges failed on "Confidence 14%" and claim counts | SKILL.md: a check plan says "Confidence: low" and counts nothing in chat. |
| 3 | 2 of 3; numbers 3 of 3, files 3 of 3 | Stopped here. |

Open: in some passing and failing replies the summary repeats the blockers as "check first", although SKILL.md forbids it; the `candidate-is-product` judges fail about 1 run in 3 for this.
