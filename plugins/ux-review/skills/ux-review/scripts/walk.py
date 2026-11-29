#!/usr/bin/env python3
"""Save evidence of a UX walk: what each page shows at desktop and phone width.

Usage:
  python walk.py URL [URL ...] [--out walk] [--widths 1280,390] [--reject SELECTOR]
                 [--block HOST] [--tabs 25] [--full] [--storage-state state.json]

For every URL and width it writes, into --out:
  <page>-<width>.json  status, final URL, title, <html lang>, bot-wall check, headings, links,
                       the first screen ("fold": headings, buttons, links and fields visible
                       without scrolling), forms with their fields (label, type, required,
                       autocomplete, inputmode), raw shortcodes in the text, a script-language
                       signal, and at desktop width a keyboard Tab log (focus order, visible focus)
  <page>-<width>.txt   the visible page text (for the fact-checker and for greps)
  <page>-<width>.png   the first screen (whole page with --full)
  requests.json        every request it blocked and every POST/PUT the page tried
  index.json           one line per page and width

Never sends anything: every request that is not GET/HEAD is aborted and logged, and so are
analytics, form backends (formspree, getform, basin, HubSpot forms…), schedulers (Calendly,
Chili Piper…) and error reporters. Non-essential cookies are rejected by clicking the first
visible match of --reject (repeatable) or of common banner buttons ("Reject all", "Decline",
"Відхилити"…). Uses Playwright's bundled Chromium only (never an installed Chrome) with a
regular desktop Chrome user agent, and always closes the browser.

Needs: pip install playwright && playwright install chromium
Exit codes: 0 done, 1 a page failed to load, 2 could not run.
"""
import argparse
import json
import os
import re
import sys
import time
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from site_facts import CHROME_UA, detect_challenge, lang_signal  # noqa: E402

MOBILE_UA = ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/142.0.0.0 Mobile Safari/537.36")

BLOCK_HOSTS = {
    "analytics": ["google-analytics.com", "analytics.google.com", "googletagmanager.com", "doubleclick.net",
                  "googleadservices.com", "connect.facebook.net", "facebook.com/tr", "clarity.ms", "hotjar.com",
                  "hotjar.io", "segment.io", "segment.com", "mixpanel.com", "amplitude.com", "posthog.com",
                  "plausible.io", "matomo.cloud", "snap.licdn.com", "px.ads.linkedin.com", "bat.bing.com",
                  "analytics.tiktok.com", "mc.yandex.ru", "fullstory.com", "heap.io", "heapanalytics.com"],
    "form": ["formspree.io", "getform.io", "usebasin.com", "basin.dev", "forms.hsforms.com", "api.hsforms.com",
             "forms.hubspot.com", "submit.jotform.com", "api.typeform.com", "formsubmit.co", "web3forms.com",
             "formkeep.com", "api.web3forms.com"],
    "scheduler": ["calendly.com", "chilipiper.com", "savvycal.com", "cal.com", "meetings.hubspot.com"],
    "errors": ["sentry.io", "ingest.sentry.io", "bugsnag.com", "rollbar.com", "logrocket.io", "datadoghq-browser-agent"],
}

REJECT_DEFAULT = [
    "#onetrust-reject-all-handler", "#CybotCookiebotDialogBodyButtonDecline", ".cky-btn-reject",
    "[data-cookiefirst-action='reject']", ".cmplz-deny", "#cookie_action_close_header_reject",
    ".cc-deny", "[data-testid='uc-deny-all-button']", "button.iubenda-cs-reject-btn",
    "button:has-text('Reject all')", "button:has-text('Reject')", "button:has-text('Decline')",
    "button:has-text('Only necessary')", "button:has-text('Necessary only')",
    "button:has-text('Відхилити')", "button:has-text('Лише необхідні')", "button:has-text('Отклонить')",
    "button:has-text('Alle ablehnen')", "button:has-text('Refuser')",
]

SHORTCODE = re.compile(r"\[[a-z_][a-z0-9_-]*(?:\s[^\]]*)?\]")

# Runs in the page; returns headings, links, fold, forms and a few page facts.
PROBE = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity !== 0; };
  const txt = e => (e.innerText || e.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 160);
  const name = e => txt(e) || e.getAttribute('aria-label') || e.getAttribute('title') || e.value ||
    (e.querySelector('img[alt]') ? e.querySelector('img[alt]').alt : '') || '';
  const labelOf = f => {
    if (f.labels && f.labels.length) return txt(f.labels[0]);
    const by = f.getAttribute('aria-labelledby');
    if (by) return by.split(/\s+/).map(i => document.getElementById(i)).filter(Boolean).map(txt).join(' ');
    return f.getAttribute('aria-label') || '';
  };
  const H = innerHeight;
  const inFold = e => { const r = e.getBoundingClientRect(); return vis(e) && r.top < H && r.bottom > 0; };
  const headings = [...document.querySelectorAll('h1,h2,h3')].filter(vis).map(h => ({level: +h.tagName[1], text: txt(h)}));
  const links = [...document.querySelectorAll('a[href]')].filter(vis).slice(0, 300).map(a => ({text: name(a).slice(0, 80), href: a.href}));
  const fold = {
    headings: [...document.querySelectorAll('h1,h2,h3')].filter(inFold).map(txt),
    buttons: [...document.querySelectorAll('button,[role=button],input[type=submit],a.button,a.btn,a[class*=button],a[class*=btn]')].filter(inFold).map(name).filter(Boolean).slice(0, 20),
    links: [...document.querySelectorAll('a[href]')].filter(inFold).map(name).filter(Boolean).slice(0, 40),
    fields: [...document.querySelectorAll('input:not([type=hidden]),select,textarea')].filter(inFold).length,
  };
  const forms = [...document.querySelectorAll('form')].map(f => ({
    id: f.id || '', action: f.getAttribute('action') || '', method: (f.getAttribute('method') || 'get').toLowerCase(),
    visible: vis(f),
    fields: [...f.querySelectorAll('input:not([type=hidden]),select,textarea')].map(x => ({
      tag: x.tagName.toLowerCase(), type: x.type || '', name: x.name || '', label: labelOf(x),
      placeholder: x.getAttribute('placeholder') || '', required: x.required || x.getAttribute('aria-required') === 'true',
      autocomplete: x.getAttribute('autocomplete') || '', inputmode: x.getAttribute('inputmode') || '',
      checked: (x.type === 'radio' || x.type === 'checkbox') ? x.checked : undefined,
      selected: x.tagName === 'SELECT' ? (x.options[x.selectedIndex] || {}).text || '' : undefined,
      visible: vis(x),
    })),
    submit: [...f.querySelectorAll('button,input[type=submit]')].map(name).filter(Boolean),
  }));
  const loose = [...document.querySelectorAll('input:not([type=hidden]),select,textarea')].filter(x => !x.form).length;
  return {
    title: document.title, lang: document.documentElement.lang || '', canonical: (document.querySelector('link[rel=canonical]') || {}).href || '',
    hreflang: [...document.querySelectorAll('link[rel=alternate][hreflang]')].map(l => ({lang: l.hreflang, href: l.href})),
    headings, links, fold, forms, fieldsOutsideForms: loose,
    tel: [...document.querySelectorAll('a[href^="tel:"],a[href^="mailto:"]')].map(a => a.getAttribute('href')).slice(0, 20),
    scrollWidth: document.documentElement.scrollWidth, viewport: innerWidth,
    text: document.body ? document.body.innerText : '',
  };
}"""

FOCUSED = r"""() => {
  const e = document.activeElement;
  if (!e || e === document.body) return null;
  const s = getComputedStyle(e), r = e.getBoundingClientRect();
  const ring = (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0) || (s.boxShadow && s.boxShadow !== 'none');
  return {tag: e.tagName.toLowerCase(), name: ((e.innerText || '').replace(/\s+/g, ' ').trim() || e.getAttribute('aria-label') || e.getAttribute('title') || e.name || e.id || '').slice(0, 80),
          href: e.getAttribute('href') || '', role: e.getAttribute('role') || '', visibleFocus: !!ring,
          onScreen: r.bottom > 0 && r.top < innerHeight && r.width > 0};
}"""


def slug(url):
    p = urlparse(url)
    s = (p.netloc + p.path).strip("/") or "page"
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-")
    return (s[:80] or "page") + (("-" + re.sub(r"[^A-Za-z0-9]+", "", p.query)[:20]) if p.query else "")


def host_rule(url, extra):
    """Why a request URL must be blocked, or None."""
    low = url.lower()
    host = urlparse(low).netloc
    for kind, hosts in BLOCK_HOSTS.items():
        for h in hosts:
            if "/" in h:
                if h in low:
                    return kind
            elif host == h or host.endswith("." + h):
                return kind
    for h in extra:
        if host == h or host.endswith("." + h.lower()):
            return "blocked by --block"
    return None


def reject_cookies(page, selectors):
    for sel in selectors:
        try:
            loc = page.locator(sel).first
            if loc.count() and loc.is_visible():
                loc.click(timeout=2000)
                page.wait_for_timeout(300)
                return sel
        except Exception:
            continue
    return None


def tab_log(page, n):
    out = []
    # start from the top of the document without clicking anything (a click could follow a link)
    page.evaluate("() => { if (document.activeElement) document.activeElement.blur(); window.scrollTo(0, 0); }")
    lead = 0
    for i in range(n):
        page.keyboard.press("Tab")
        f = page.evaluate(FOCUSED)
        if f is None and not out and lead < 2:  # the first Tab may only focus the document
            lead += 1
            page.keyboard.press("Tab")
            f = page.evaluate(FOCUSED)
        if f is None:
            out.append({"i": i + 1, "tag": "body", "name": "(focus left the page or is on body)"})
            continue
        f["i"] = i + 1
        out.append(f)
    return out


def walk_one(ctx, url, width, a, log):
    page = ctx.new_page()
    posts = []

    def on_route(route):
        req = route.request
        why = None
        if req.method not in ("GET", "HEAD"):
            why = f"{req.method} blocked (never submit)"
        else:
            kind = host_rule(req.url, a.block)
            if kind:
                why = f"{kind} blocked"
        if why:
            entry = {"page": url, "width": width, "method": req.method, "url": req.url[:300], "why": why}
            if req.method not in ("GET", "HEAD"):
                posts.append(entry)
            log.append(entry)
            return route.abort()
        return route.continue_()

    page.route("**/*", on_route)
    res = {"url": url, "width": width}
    try:
        resp = page.goto(url, wait_until="domcontentloaded", timeout=a.timeout * 1000)
        try:
            page.wait_for_load_state("load", timeout=a.timeout * 1000)
        except Exception:
            pass
        res["status"] = resp.status if resp else None
        res["final_url"] = page.url
        res["cookie_reject"] = reject_cookies(page, a.reject + REJECT_DEFAULT)
        page.evaluate("scrollTo(0,0)")
        page.wait_for_timeout(300)
        p = page.evaluate(PROBE)
        text = p.pop("text") or ""
        res.update(p)
        res["challenge"] = detect_challenge(res["status"] or 0, p.get("title"), text, len(text))
        res["lang_signal"] = {"text": lang_signal(text), "title": lang_signal(p.get("title") or "")}
        res["shortcodes"] = sorted(set(SHORTCODE.findall(text)))[:30]
        declared, guess = (p.get("lang") or "")[:2].lower(), res["lang_signal"]["text"]["guess"]
        if declared and guess and ((declared in ("uk", "ru") and guess not in (declared, "cyrillic")) or
                                   (declared not in ("uk", "ru", "be", "bg", "sr", "mk", "kk") and guess != "latin")):
            res["lang_mismatch"] = f"<html lang={p.get('lang')}> but the text looks {guess}"
        res["sideways_scroll"] = p["scrollWidth"] > p["viewport"] + 1
        base = os.path.join(a.out, f"{slug(url)}-{width}")
        with open(base + ".txt", "w", encoding="utf-8") as f:
            f.write(text)
        page.screenshot(path=base + ".png", full_page=a.full)
        if width >= 1000 and a.tabs:
            try:
                res["tab_log"] = tab_log(page, a.tabs)
            except Exception as e:  # a Tab + focus handler that navigates, a dialog…
                res["tab_log_error"] = str(e).splitlines()[0][:200]
        res["posts_blocked"] = posts
        with open(base + ".json", "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
        res["files"] = [base + ".json", base + ".txt", base + ".png"]
    except Exception as e:
        res["error"] = str(e).splitlines()[0][:300]
    finally:
        page.close()
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("urls", nargs="+")
    ap.add_argument("--out", default="walk")
    ap.add_argument("--widths", default="1280,390", help="comma-separated viewport widths (default 1280,390)")
    ap.add_argument("--reject", action="append", default=[], help="CSS selector of the cookie banner's reject button (repeatable)")
    ap.add_argument("--block", action="append", default=[], help="extra host to block, e.g. the form's action host (repeatable)")
    ap.add_argument("--tabs", type=int, default=25, help="Tab presses for the keyboard log at desktop width (0 = skip)")
    ap.add_argument("--full", action="store_true", help="full-page screenshots instead of the first screen")
    ap.add_argument("--storage-state", help="Playwright storage state JSON (a logged-in test account the owner gave you)")
    ap.add_argument("--timeout", type=int, default=30, help="seconds per page load")
    ap.add_argument("--pause", type=float, default=1.0, help="seconds between pages (politeness; default 1)")
    a = ap.parse_args(argv)
    try:
        widths = [int(w) for w in a.widths.split(",") if w.strip()]
    except ValueError:
        print("--widths must be numbers, e.g. 1280,390")
        return 2
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright is not installed: pip install playwright && playwright install chromium")
        return 2
    os.makedirs(a.out, exist_ok=True)
    log, index, failed = [], [], 0
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()  # bundled Chromium only
        except Exception as e:
            print(f"no bundled Chromium: run `playwright install chromium` ({str(e).splitlines()[0]})")
            return 2
        try:
            for w in widths:
                mobile = w < 700
                ctx_args = dict(viewport={"width": w, "height": 844 if mobile else 900},
                                user_agent=MOBILE_UA if mobile else CHROME_UA, locale="en-US")
                if mobile:
                    ctx_args.update(is_mobile=True, has_touch=True, device_scale_factor=2)
                if a.storage_state:
                    ctx_args["storage_state"] = a.storage_state
                ctx = browser.new_context(**ctx_args)
                try:
                    for i, url in enumerate(a.urls):
                        if i or w != widths[0]:
                            time.sleep(a.pause)
                        r = walk_one(ctx, url, w, a, log)
                        failed += 1 if r.get("error") else 0
                        index.append({k: r.get(k) for k in ("url", "width", "status", "final_url", "title", "lang", "challenge",
                                                            "cookie_reject", "sideways_scroll", "shortcodes", "lang_mismatch", "error", "files")})
                        flag = r.get("error") or r.get("challenge") or ""
                        print(f"{w:>5}px {r.get('status')} {url} {('· ' + flag) if flag else ''}")
                finally:
                    ctx.close()
        finally:
            browser.close()
    with open(os.path.join(a.out, "requests.json"), "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=1)
    with open(os.path.join(a.out, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    posts = [x for x in log if x["method"] not in ("GET", "HEAD")]
    print(f"{len(index)} page views → {a.out}/; blocked {len(log)} requests, of them {len(posts)} POST/PUT (nothing was sent)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
