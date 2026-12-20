# Status

Living state of the work. Update at the end of every session. Public repo: no real site names, client data or private links here.

**Version:** 1.3.0 (2026-11-29, pushed 2026-11-30). Release-prep changes from 2026-12-20 are on `main` without a version bump.

## Done recently

- Open gaps closed (2026-12-21): lens scores may be `null` (schema, validator, template, hands-off); an audit with no scored lens shows "Cannot confirm ready" and cannot use `{health}` or `launch.ready: true`; the launch reply lists every unverified point under "Blockers". Tests 78 of 78. Versioning: no bump until the marketplace release, which will be 1.0.0 (maintainer decision 2026-12-21).
- Release prep, part 2 (2026-12-20): shared core knows the new name `seo-lens-audit`. GitHub description and topics set. Version, tag and release: maintainer.
- Release prep (2026-12-20, local): `walk.py` no longer hangs on Playwright 1.58 (no `ws.close()` in the sync handler; tests 72 of 72 on 1.58 and 1.65); SKILL.md covers a product that cannot be opened; plugin evals 3 of 3, trigger evals 18 of 18. Details in `evals/results.md`.
- Review round 2 (local): walk.py arms the navigation guard as soon as domcontentloaded returns, runs the cookie-reject click offline, passes raw HTML (page.content()) plus the visible-text length to site_facts.detect_challenge, and exits 2 on a Playwright without route_web_socket (<1.48); build_report embeds every `<` as `\u003c`. New checks in tests/run_tests.sh (consent ping, script-only challenge marker, old Playwright, `<!--` in text).
- Review round 3 (Codex, local): walk.py aborts script requests (fetch/XHR/beacon) from the reject click until the page closes (a delayed GET after going back online was sent); custom `rules` add to the defaults; shared core: site_facts refuses a redirect or sitemap entry from a public site into a local/private address; claims.py --check takes audit.json and fails when the top-3 header was edited; diff_audit gives a clean error on a non-object item; the hook validates a file whose unknown "skill" matches no schema (with a warning) instead of staying silent; NaN/Infinity rejected; source fields type-checked; credential URLs caught in userinfo and percent-encoded names.
- 1.3.0 (core v2, 2026-11-29): shared core copied (site_facts, diff_audit, claims, validation hook, shared data-sources block); optional launch / prev / decisions / attachments / next_audit / source id-url-date-period-via / glossary aliases / ops key; blockers strip; tasks.json shared shape; ux items: named host is the product, launch-readiness mode, five-second test (`entry`), persona `arrival` + `persona_src`, stopped tasks out of the done denominator, `walk.py`, never-submit recipe, multilingual + shortcode + B2B quote-modal checks, GSC as evidence, 5 worst tasks for the test plan, uk plurals, KPI connector words, check_report widest element; plugin README/LICENSE/evals; `tests/run_tests.sh` (35 checks incl. walk.py on a local fixture).
- 1.0.0: 10 UX lenses, cognitive walkthrough of key tasks, Nielsen heuristics and severity, ICE; report template with tasks as rows of steps coloured by friction; 5-task usability-test plan; hands-off file (`handoff.md` + `tasks.json`) with task/step, heuristics, proposed change and a usability check per issue; `check_report.py` for desktop, tablet and phone.
- 1.0.1: review only the named production domain; prove missing pages with menus, sitemap and same-origin requests.
- 1.1.0–1.2.0: one product per review; a competitor task is reframed as "find why to choose this product" (comparison or "why us" page reachable from the navigation).
- Public demo with the fictional product "Parcelly".
- First real run: B2B SaaS marketing site, public pages, buyer persona, 5 tasks (logged anonymised in `evals/results.md`).

## In progress

- Nothing open in this repo.

## Next

0. `launch-candidate` plugin eval passes 2 of 3 runs (2026-12-21): replies sometimes repeat the blockers in the summary. See `evals/results.md`.
1. Maintainer: review and push the 1.3.0 commits; create git tags v1.0.0–v1.3.0 and a GitHub Release (the session cannot push tags).
2. Maintainer: share the public demo artifact publicly (it is published but private until shared).
3. Test the install in Claude Code desktop and in the Claude app (upload the ZIP).
4. Run trigger evals from `evals/trigger-evals.json` with the skill-creator skill; tune the description. Done 2026-12-20, see `evals/results.md`.
5. Add a Ukrainian demo (`example-audit.json` with `lang: uk`) and a screenshots-only scenario run.
6. Run a real phone check (touch, real viewport) instead of a 390px frame; add an accessibility scanner run when the shell can reach the site.
7. Run the plugin eval cases (`claude plugin eval plugins/ux-review`) and log the scores (done 2026-12-20); add a square icon (`.claude-plugin/icon.png`, the only `validate --strict` directory warning).
8. Research items not done yet (from the installed-skills comparison): per-fold CTA reachability and the "almost left" screen on phone (optional step `fold`); multi-persona conflict matrix (max 2 extra personas); usability-test `metrics` per task + guardrail + recruit-count reason; keyboard pass as a 7-item checklist counted in the accessibility lens; optional `search.py` prompts from ui-ux-pro-max.
9. Real-run test of `walk.py` on a live site (cookie banners in the wild, a site with a captcha for headless agents); consider `--click` steps to open a modal before dumping.

## Open questions

- Should the report also render a funnel when analytics are connected, next to the task strip?
- Move the shared report core into its own repo once the sibling skills stabilise?

## Links

- Public demo (EN): https://claude.ai/artifact/XFAybtaGhMsL5E9EEuadcA
