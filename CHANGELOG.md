# Changelog

## Unreleased

- `audit.json` files from `seo-lens-audit` (the new name of `seo-audit`) are recognized; the old name still works.
- Fixed: `walk.py` hung forever on Playwright 1.58 when a page opened a WebSocket. The socket still never reaches its server.
- When the product cannot be opened, the skill still delivers the report, the hands-off file and the test plan as a check plan: hypotheses only, every step "not tested", every task "Not walked".
- Launch reviews name the candidate and the baseline in the chat reply and can answer "cannot confirm ready".
- A check plan (nothing could be opened) now leaves every lens score empty (`s: null`) instead of a placeholder 50. The report shows "—" for each lens and the launch verdict "Cannot confirm ready"; the hands-off brief says the same.
- A launch check that measured nothing answers in a fixed shape: one "Candidate · Baseline · Verdict" line, every unchecked point under "Blockers" as "Not verified: ...", "Confidence: low", no time estimates.
- Fixed: the hands-off brief showed "worst friction 0/3" for a task that was not walked; it now says "not tested".

## 1.3.0 - 2026-11-29

- **The host you name is the product**, even a subdomain. New start question: is a redesign or migration in progress? With a launch candidate the review runs in launch-readiness mode: the report opens with a ready / not ready verdict and its blockers, and the hands-off brief starts with them.
- **Blockers strip**: every severity-4 issue is pinned above the ICE table, so a hard but critical fix cannot sink to the bottom.
- **Five-second test** on each entry page (what is this, is it for me, what next, at 390px), shown above the task strip.
- **Persona with an origin**: the arrival query (Search Console is the best source) and where each persona attribute came from (owner, data, or assumption). When the persona arrives from search, the walk starts on that landing page.
- Tasks stopped on purpose before a submit no longer count as "not done": the KPI reads "1 of 4 (+1 stopped)".
- **`walk.py`** saves evidence of the walk with Playwright: page text, headings, links, the first screen, form fields (with pre-selected options), raw shortcodes, a language check and a keyboard Tab log at 1280 and 390px. It rejects cookies, blocks analytics, form backends and schedulers, and aborts every POST.
- **Never-submit recipe**: block the form endpoint before trying an empty submit to see validation messages; an in-page `#anchor` form that only opens another form may be used after checking its markup and network.
- New checks: multilingual sites (the switch keeps the page, same forms in every language, text matches `<html lang>`), raw WordPress shortcodes in rendered pages, B2B quote modals (wrong defaults per entry page, context carried from the page, a response-time promise), Search Console queries as decision-support evidence, a services/B2B reading of the lenses, proving content is absent by grepping the sitemap pages.
- **Since the last audit**: with a previous `audit.json` (any skill of this family) `diff_audit.py` compares runs; the report and the hands-off brief list each earlier finding as fixed, partly fixed, open, new, decided or no longer applying. Owner decisions are listed once as "Decided — do not re-propose".
- **Fact-check checklist**: `claims.py` lists every number and quotation with its source for a separate reviewer; unresolved claims cannot stay in the top 3.
- Sources take an id, URL, date, period and how they were read; stale sources and API keys in URLs are flagged. Attachments (walk evidence, crawl files) and a re-run date are listed in the data section and the brief.
- `site_facts.py` for page facts, polite sitemap crawls and bot-wall checks; a plugin hook validates `audit.json` after every write.
- `validate_audit.py --top3` names the three issues that need full plans and warns when a tie decides rank 3; `depends` must name a real issue.
- `tasks.json` uses the shape shared by the audit-skills family (`skill`, `version`, `site`, `launch`, `tasks`, `previous`, `decisions`).
- Report: Ukrainian plurals, KPI words in the body font (prefer "1 / 4" in Ukrainian), glossary aliases for inflected terms, sources that wrap, amber text with better contrast, and status marks that carry a label or glyph, not colour alone. `check_report.py` names the widest element when a page scrolls sideways.
- Review fixes: `walk.py` cancels every form submit (GET forms too) from an init script, holds navigations after the first load, closes popups and WebSockets, blocks service workers, routes the whole browser context, runs the Tab pass offline, matches blocked hosts by host name (ports no longer bypass it) and clicks reject buttons only inside a consent banner; the final count is per method. The validator reports malformed items, dates and an unsupported `lang` as errors instead of crashing (and `lang` never reaches the page unescaped); `depends` accepts an issue number in the schema too; "(+N stopped)" appears only on the completion KPI (`{done}` with `{tasks}`); an empty glossary key no longer hangs the report.

## 1.2.0 - 2026-11-24

- A competitor task is reframed, not dropped: "find why to choose this product over alternatives" — is there a comparison or "why us" page on the product, and can the navigation reach it?
- Decision support checks that page: exists, linked from the main navigation, reasons in one place, each backed by proof.
- Start questions suggest the why-us task for buyer personas.

## 1.1.0 - 2026-11-24

- One product per review: no competitors' sites, review sites or comparisons with other products; a competitor task is dropped with a note and replaced with a task on the product itself.
- Decision support now covers the product's own plans, setup path and integrations.
- Data sources: "Search results and third-party pages" replaced with "Outside the product: not used".

## 1.0.1 - 2026-11-24

- Stay on the domain the person named: subdomains such as `get.` or `staging.` are noted, not reviewed as the product.
- Before reporting a missing page, check menus, the sitemap and likely URLs with a same-origin request; a `no-cors` response (status 0) is not evidence.

## 1.0.0 - 2026-11-24

First public release.

- 10 UX lenses in 5 groups: Nielsen's 10 heuristics, key task walkthroughs (cognitive walkthrough: know / see / recover), information architecture and navigation, content and microcopy, forms and friction, error and empty states, trust and reassurance, decision support, accessibility basics, mobile ergonomics.
- Process: data-source check (ok / demo / no), up to 4 skippable start questions, live walk of every task at desktop and phone width with a keyboard pass, issues labelled observed or hypothesis, Nielsen severity (1-4) and ICE, top 3 with alternatives, threshold and pre-mortem.
- Report template (same look as product-lens-audit): tasks as rows of steps coloured by friction, lens radar, walkthrough tables, heuristics breakdown, impact-effort matrix, issues table with severity filter, full plan with proposed change and a usability check per issue, 5-task usability-test plan, data and confidence. Tooltips for every term, stacked tables on phones, dark theme, English and Ukrainian labels, "no data" for unknown numbers.
- `scripts/validate_audit.py`, `build_report.py`, `build_handoff.py` (handoff.md + tasks.json with task/step, heuristics, proposed change and test script), `check_report.py` (desktop, tablet, phone).
- Example: fictional "Parcelly" (`assets/example-audit.en.json`, `assets/example-handoff.en.md`).
